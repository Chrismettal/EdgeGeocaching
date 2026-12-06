"""The reconciliation as a table the user edits: the unit's rows, the lists'
rows, and one box per row deciding whether it goes into the written file.

Decisions in force this round (the reference directory's current Q&A round):

* **Only a checked row deletes.** The old rule - a device record absent from the
  loaded list is dropped - is gone. Lists only add and update; a device row
  survives unless its box is unchecked. Absence from a file no longer means
  anything, which is exactly why the table exists: an accidentally short list
  cannot quietly delete saved locations any more.
* **One box works both ways.** Unchecking a row the unit already holds deletes
  it from the device; unchecking a row that only a list holds keeps it out of
  the file. Same column, same click.
* **Foreign rows** (a record whose Name is not a GC code) are in the table with
  the box active: not a cache, kept by default, deletable when told to be.
* **Last loaded wins.** The same code in two ``.loc`` files takes the later
  file's point, Comment and name, and the row says which file it came from.
* **A code in both files is rewritten from the list**, as decided earlier:
  Name, latitude, longitude and Description come from the list. A device row in
  no list travels byte-for-byte, unknown fields and all.
* **Always delete, then push** - see :meth:`build`'s note and ``AGENTS.md``:
  the inbox file merges, so this file replacing the unit's file is what makes
  the unchecked rows actually disappear, and re-pointed values land.
* Above **100** rows the app refuses and says the cap is a decision, not a
  measured device limit.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

from .fit import LocationsFile, SavedLocation
from .loc import read_loc

CAPACITY = 100


class SyncError(Exception):
    """The table cannot be sent; the reason is always stated."""


@dataclass
class Row:
    """One row of the table: one code, the values that will be written, the box.

    ``device`` is the record the unit holds for that code, when it holds one;
    ``from_list`` says whether the values in this row came from a ``.loc`` file
    and therefore have to be written over the unit's bytes.
    """

    key: str                        # the GC code, or a foreign record's Name
    code: str | None                # None when the row is foreign content
    label: str                      # the cache name, or a foreign Name
    lat: float
    lon: float
    description: str                # Description (field 6) as it will be written
    source: str                     # "device", or the .loc file the values came from
    from_list: bool = False
    device: SavedLocation | None = None
    include: bool = True            # the checkbox

    @property
    def state(self) -> str:
        """The colour the table draws this row in."""

        if not self.include:
            return "out"            # red: deleted, or never written
        return "stay" if self.device else "new"   # blue, green

    @property
    def values(self) -> tuple:
        """What the table shows for this row, in column order."""

        return ("x" if self.include else "-", self.key, self.label,
                f"{self.lat:.6f}", f"{self.lon:.6f}", self.source)


class Table:
    """The pane's state: the device's rows, the loaded lists' rows, one box each."""

    def __init__(self):
        self.rows: list[Row] = []
        self.other: list[tuple] = []  # list entries without a GC code: never rows
        self.device_file: LocationsFile | None = None

    # --- the two halves --------------------------------------------------

    def set_device(self, file: LocationsFile) -> str:
        """Rows for what the unit holds now.

        A re-read replaces only the device half: rows loaded from a list keep
        their values and their boxes, and a code in both files becomes one row.
        A device row whose object is no longer on the unit goes away, because
        the unit is the authority for that half and nothing else can re-add it.
        """

        if file.problems:
            raise SyncError("the device's Locations.fit does not add up: "
                            + "; ".join(file.problems))
        self.device_file = file
        on_unit = {record.code or record.name for record in file.records}
        self.rows = [row for row in self.rows
                     if row.device is None or row.key in on_unit]
        by_key = {row.key: row for row in self.rows}
        for record in file.records:
            key = record.code or record.name
            row = by_key.get(key)
            if row is not None:
                row.device = record
                if not row.from_list:
                    # the values still come from the unit, so they follow it
                    row.lat, row.lon, row.description = (
                        record.lat, record.lon, record.description)
                continue
            self.rows.append(Row(
                key=key, code=record.code,
                label=record.description or record.name,
                lat=record.lat, lon=record.lon,
                description=record.description, source="device",
                device=record))
            by_key[key] = self.rows[-1]
        return file.describe()

    def add_list(self, path: str) -> str:
        """Append one ``.loc`` list: rows it names, values it states.

        Decided with the table: several lists may be loaded in one session and
        they accumulate, and where two of them carry the same code the later
        load wins, so the file that was fed last is the one whose point and
        Comment the row shows. ``.loc`` carries no ``archived``/``available``
        flag, so every cache in it becomes a row and filtering happens when the
        file is made.
        """

        caches, other = read_loc(path)
        name = os.path.basename(path)
        by_key = {row.key: row for row in self.rows}
        new_rows = onto_rows = 0
        for cache in caches:
            row = by_key.get(cache.code)
            if row is None:
                self.rows.append(Row(
                    key=cache.code, code=cache.code, label=cache.name,
                    lat=cache.lat, lon=cache.lon, description=cache.name,
                    source=name, from_list=True))
                by_key[cache.code] = self.rows[-1]
                new_rows += 1
            else:
                onto_rows += 1
                row.label = cache.name
                row.lat, row.lon, row.description = (
                    cache.lat, cache.lon, cache.name)
                row.source = name
                row.from_list = True
        self.other += list(other)
        extra = (f"; {len(other)} entries without a GC code, not rows"
                 if other else "")
        return (f"{len(caches)} caches from {name}: {new_rows} new row(s), "
                f"{onto_rows} row(s) already in the table, rewritten from "
                f"this file{extra}")

    def toggle(self, index: int) -> Row | None:
        """Flip one row's box. The table does not know about devices or files."""

        if not 0 <= index < len(self.rows):
            return None
        row = self.rows[index]
        row.include = not row.include
        return row

    # --- what the table means ---------------------------------------------

    def counts(self) -> tuple:
        """The Apply prompt's numbers: delete, keep, add (+ rows withheld)."""

        add = sum(1 for row in self.rows
                  if row.include and row.device is None)
        keep = sum(1 for row in self.rows if row.include and row.device)
        drop = sum(1 for row in self.rows if not row.include and row.device)
        withheld = sum(1 for row in self.rows
                       if not row.include and row.device is None)
        return add, keep, drop, withheld

    def prompt(self) -> str:
        """The sentence the confirmation gate shows, in the user's wording."""

        add, keep, drop, withheld = self.counts()
        text = (f"This will delete {drop}, keep {keep}, and add {add} "
                "locations to your device")
        if withheld:
            text += (f" ({withheld} loaded row(s) unchecked, so not written)")
        return text

    def removed(self) -> list:
        """Device rows whose box is unchecked: the entries this run deletes."""

        return [row for row in self.rows
                if not row.include and row.device is not None]

    def describe(self) -> str:
        """A short report for the debug box: counts, then the rows that are
        not simply staying."""

        add, keep, drop, withheld = self.counts()
        lines = [self.prompt(),
                 f"rows {len(self.rows)}, foreign "
                 f"{sum(1 for row in self.rows if row.code is None)}"]
        for row in self.rows:
            if row.state == "out" or row.code is None:
                lines.append(f"   {row.state:<4} {row.key}  {row.label}"
                             f"  (from {row.source})")
        if self.other:
            lines.append("   no GC code, never a row: "
                         + ", ".join(code for code, _name in self.other))
        return "\n".join(lines)

    # --- the file the table describes -------------------------------------

    def build(self) -> LocationsFile:
        """Render every checked row and nothing else.

        Omission here *is* a deletion, because Apply deletes the unit's
        ``Locations.fit`` before pushing this file - measured route, see
        ``AGENTS.md`` and the Apply docstring in :mod:`edge_caching.gui`. A row
        in no list travels as the device's own bytes, so the fields whose
        meaning is unknown and the icon index survive untouched; a row the lists
        state is rewritten from those values, which is what lets a moved point
        and a missing Comment land.
        """

        device = self.device_file
        if device is None:
            raise SyncError(
                "the device has not been read in this session, so there is no "
                "file to rewrite and no record to copy a new one from")
        included = [row for row in self.rows if row.include]
        if len(included) > CAPACITY:
            raise SyncError(
                f"the table holds {len(included)} saved locations: the app refuses "
                f"above {CAPACITY}, the cap in force, and does not probe the "
                "device's real limit")
        template = device.records[0] if device.records else None
        if template is None and any(row.device is None for row in included):
            raise SyncError(
                "the device's Locations.fit holds no saved-location record to "
                "copy from; the app will not invent a record layout")
        records = []
        for row in included:
            if row.device is not None and not row.from_list:
                records.append(row.device)  # the unit's bytes, unchanged
                continue
            base = row.device if row.device is not None else template
            records.append(SavedLocation.parse(
                base.edit_to(row.code, row.lat, row.lon,
                             description=row.description), device.layout))
        result = device.with_records(records)
        payload = result.render()  # raises if the CRC self-check fails
        check = LocationsFile(payload, device.path)
        if check.problems:
            raise SyncError("refusing to write: " + "; ".join(check.problems))
        if len(check.records) != len(records):
            raise SyncError(
                f"the rewritten file reads back with {len(check.records)} saved "
                f"locations, not {len(records)}")
        return result


def identical(candidate: LocationsFile, device: LocationsFile) -> bool:
    """Would the rewrite change the bytes the unit holds?

    Records are compared by their raw bytes, ignoring order: the unit re-orders
    what it absorbs and renumbers field 254, so order carries no meaning. This
    is the only test behind the refusal to Apply: a run that would come out
    identical never opens a session on the device, because it would still delete
    that file and cost a boot for no effect.
    """

    return sorted(row.raw for row in candidate.records) == sorted(
        row.raw for row in device.records)

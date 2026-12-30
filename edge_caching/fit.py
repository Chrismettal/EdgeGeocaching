"""Minimal FIT reader and writer for the Edge 1050 saved-locations file.

* 14-byte header, then the data block, then a 2-byte trailer.
* CRC is CRC-16, reflected, polynomial ``0xA001``, init 0, no final xor.
  ``header_crc`` covers header bytes 0..12, the trailer is the CRC of the whole
  data block written little-endian, and the CRC of the entire file - both CRCs
  included - is ``0x0000``. That last one is the self-check run before every
  write.
* The data block is read **message by message**. It opens with definition
  messages, each naming its message id and the ``(id, size, type)`` of every
  field it declares, and a data message carries no size of its own: its length
  comes from the definition before it. Saved locations are message 29's data
  messages, and every other message in the block - the device's identity
  messages, a definition this app does not use - travels back out byte-for-byte.
  Nothing is located by searching for a byte pattern any more: the frame scan
  this module used to make stopped at the first record whose frame did not
  match and put everything after it in a blob it never read, which is how saved
  locations could sit on the unit and still never reach the table.
* A saved-location record needs **no template**: this module writes one from
  :data:`RECORD_LAYOUT`, either by copying a device record and changing the
  fields the app understands or by making a record from scratch. That is
  deliberate: needing a record to copy meant a unit with no saved locations
  could not be given one. The bytes this app does not set come from
  :data:`RECORD_DEFAULTS`, and they are not guesswork - those fields, and the
  42-byte definition message itself, are byte-identical in all 20
  ``Locations.fit`` files read from this unit.
* A record is modified by copying the device's bytes and overwriting only the
  fields the app knows the meaning of: Name, latitude, longitude and the
  Description (field 6). The icon index (field 3) is parsed and never written
  into a record that came from the unit - measured, values other than the 81
  the device writes for its own caches draw symbols the map reserves for itself
  (an elephant, an airport), so a copied record keeps whatever it had. A record
  this module **creates** has to carry something there, and it carries 81.
* A file with no saved locations carries no definition for message 29 at all:
  measured, the device's own empty ``Locations.fit`` is 110 bytes holding only
  its identity messages, so that is the shape written when the table is empty -
  a dangling definition with nothing under it is never sent.
"""

from __future__ import annotations

import re
import struct
from dataclasses import dataclass

HEADER_SIZE = 14
POLY = 0xA001

#: Saved locations are message 29 - ``global_id`` in the definition message -
#: whose records and definition carry type byte 2.
RECORD_MESSAGE = 29
RECORD_LOCAL = 2

#: First five bytes of any saved-location record: FIT record type 29 plus field
#: 253. No longer used to find records - the walk uses the type byte and the
#: definition - only to report a record whose first field is not what the unit
#: writes for its own.
RECORD_TAG = 1165490472
RECORD_START = b"\x02" + struct.pack("<I", RECORD_TAG)
RECORD_SIZE = 121

NAME_OFFSET = 5
NAME_SIZE = 32
LAT_OFFSET = 37
LON_OFFSET = 41
ICON_OFFSET = 63
ICON_SIZE = 2
DESCRIPTION_OFFSET = 69
DESCRIPTION_SIZE = 50
SEMICIRCLE_TO_DEG = 180.0 / 2**31

#: The icon index the unit writes for its own saved locations (measured in all
#: 20 files read from it); other values draw symbols the map reserves.
ICON_CACHE = 81

# A geocache code as it sits in a record's Name: "GC" plus the site's id, 1-7
# characters (GC1 is a real early code, and the code-first rule makes Name the
# code alone). Anything else in Name is foreign content.
GC_CODE = re.compile(r"^GC[0-9A-Z]{1,7}$")

#: ``id, size, FIT type byte`` of every field of a saved-location record, in the
#: order the device's own definition message lists them. Read from that message
#: in every sample this unit produced: 42 byte-identical bytes every time, which
#: is what lets this module write that definition itself when a file - the empty
#: one, or one this app makes - carries none.
RECORD_FIELDS = (
    (253, 4, 0x86),
    (0, 32, 0x07),
    (1, 4, 0x85),
    (2, 4, 0x85),
    (18, 16, 0x02),
    (254, 2, 0x84),
    (3, 2, 0x84),
    (4, 2, 0x84),
    (5, 2, 0x84),
    (6, 50, 0x07),
    (17, 1, 0x00),
    (21, 1, 0x00),
)

#: Field id -> (offset, size) of a saved-location record, counted from the record
#: start, the record-type byte included: derived from :data:`RECORD_FIELDS`, and
#: re-read from the file's own definition message when one is present
#: (:func:`_layout_from`).
RECORD_LAYOUT = {
    field_id: (1 + sum(size for _fid, size, _typ in RECORD_FIELDS[:index]), size)
    for index, (field_id, size, _typ) in enumerate(RECORD_FIELDS)
}

#: The bytes a record this app creates carries in every field whose meaning it
#: does not set. Measured, not invented: each value is identical in all 20
#: files read from the unit - fields 253, 18, 4, 5, 17 and 21 - so a created
#: record is byte-identical to a device record in all but Name, position,
#: point, icon and Description.
RECORD_DEFAULTS = {
    253: struct.pack("<I", RECORD_TAG),
    18: b"\xff" * 16,                  # sixteen uint8s, unset
    4: b"\xff\xff",                    # the altitude slot, unset
    5: b"\xff\xff",                    # unknown uint16, unset
    17: b"\xff",
    21: b"\x01",
}


class FitError(Exception):
    """The file is not the shape this unit was measured to write."""


def crc16(data: bytes) -> int:
    """CRC-16, reflected, polynomial 0xA001, init 0, no final xor."""

    check = 0
    for byte in data:
        check ^= byte
        for _ in range(8):
            if check & 1:
                check = (check >> 1) ^ POLY
            else:
                check >>= 1
    return check & 0xFFFF


def to_semicircles(degrees: float) -> int:
    return int(round(degrees * 2**31 / 180))


def to_degrees(value: int) -> float:
    return value * SEMICIRCLE_TO_DEG


def record_definition() -> bytes:
    """The message declaring a saved-location record, 42 bytes.

    :meth:`LocationsFile.render_with` writes this when the file it rebuilds
    carries none - the device's empty ``Locations.fit`` has no definition for
    message 29, and a file with records must still tell the unit how they are
    laid out. The bytes come from :data:`RECORD_FIELDS`, read from the device's
    own definition message, so this reproduces the unit's message instead of
    inventing one.
    """

    out = bytearray([0x40 | RECORD_LOCAL, 0x00, 0x00])  # type, reserved, endian
    out += struct.pack("<H", RECORD_MESSAGE)
    out.append(len(RECORD_FIELDS))
    for field_id, size, type_byte in RECORD_FIELDS:
        out += bytes((field_id, size, type_byte))
    return bytes(out)


def _walk_block(block: bytes):
    """``(kind, global_id, raw)`` per message, and the fields each declares.

    A definition message (header bit ``0x40``) names its global message id and
    the ``(id, size, type)`` of each field it declares, so the data messages
    after it can be sized. When a data message has no definition to size it - a
    message type this file never declares - the walk cannot go past it: the
    rest of the block comes back as one ``opaque`` message and the reason goes
    in ``notes``, because a block this module cannot read must still come back
    out of it unchanged. A definition cut short by the end of the block is a
    broken file, and :func:`_problems` has already checked the length and both
    CRCs by then, so it raises.

    Returns ``(messages, declared, notes)``: ``declared`` maps the type byte a
    definition gave to its message id and field triples, which is what
    :func:`_layout_from` reads instead of re-parsing bytes.
    """

    declared: dict[int, tuple[int, list[tuple[int, int, int]]]] = {}
    messages: list[tuple[str, int, bytes]] = []
    notes: list[str] = []
    offset = 0
    while offset < len(block):
        start = offset
        head = block[offset]
        local = head & 0x0F
        offset += 1
        if head & 0x40:
            if len(block) < start + 6:
                raise FitError(
                    f"definition message at byte {start} runs past the data "
                    "block")
            if head & 0x20:
                raise FitError(
                    f"the definition at byte {start} carries developer fields, "
                    "which this module cannot size: nothing is written over a "
                    "file it cannot read")
            global_id = block[start + 3] | (block[start + 4] << 8)
            count = block[start + 5]
            if len(block) < start + 6 + 3 * count:
                raise FitError(
                    f"the definition at byte {start} declares {count} fields "
                    f"and the data block ends inside them")
            fields: list[tuple[int, int, int]] = []
            for index in range(count):
                fields.append((block[start + 6 + 3 * index],
                               block[start + 7 + 3 * index],
                               block[start + 8 + 3 * index]))
            offset = start + 6 + 3 * count
            declared[local] = (global_id, fields)
            messages.append(("definition", global_id, block[start:offset]))
        else:
            entry = declared.get(local)
            if entry is None:
                messages.append(("opaque", -1, block[start:]))
                notes.append(
                    f"a {local} message at byte {start} has no definition: "
                    f"{len(block) - start} bytes of this file are not saved "
                    "locations and could not be read")
                break
            global_id, fields = entry
            for _fid, size, _typ in fields:
                offset += size
            if offset > len(block):
                raise FitError(
                    f"the {local} message at byte {start} is cut short: its "
                    f"definition asks for {offset - start} bytes, the data block "
                    f"has {len(block) - start}")
            messages.append(("data", global_id, block[start:offset]))
    return messages, declared, notes


def _layout_from(declared) -> dict[int, tuple[int, int]]:
    """The saved-location layout as this file declares it, or the measured one.

    Offsets are counted from the start of the record, the record-type byte
    included. A file carrying no definition for message 29 - a unit with zero
    saved locations, measured as the 110-byte ``Locations.fit`` - gets
    :data:`RECORD_LAYOUT` back, and writing one of those still works because
    this module emits that definition itself (see :func:`record_definition`).
    A file whose definition puts Name, latitude or longitude elsewhere is
    refused: reading records whose fields sit where they were not measured to
    sit is guessing at data on the user's device, which is a different thing
    from writing records this code measured, and that is allowed.
    """

    for global_id, fields in declared.values():
        if global_id != RECORD_MESSAGE:
            continue
        layout: dict[int, tuple[int, int]] = {}
        offset = 1  # the record-type byte
        for fid, size, _typ in fields:
            layout[fid] = (offset, size)
            offset += size
        differ = [fid for fid in (253, 0, 1, 2, 254, 3, 6)
                  if layout.get(fid) != RECORD_LAYOUT.get(fid)]
        if differ or offset != RECORD_SIZE:
            raise FitError(
                "the device declares message 29 as "
                + ", ".join(f"{fid} at {pos}+{size}"
                            for fid, (pos, size) in layout.items())
            + f" ({offset} bytes): not the layout measured on this unit")
        return layout
    return RECORD_LAYOUT


def _padded(text: str, size: int, encoding: str = "utf-8") -> bytes:
    """A FIT string field: zero-padded, never cut in the middle of a character."""

    encoded = text.encode(encoding)
    if len(encoded) > size:
        encoded = encoded[:size].decode(encoding, "ignore").encode(encoding)
    return encoded.ljust(size, b"\x00")


def _read_string(raw: bytes, layout: dict[int, tuple[int, int]], fid: int) -> str:
    offset, size = layout[fid]
    return raw[offset:offset + size].split(b"\x00")[0].decode("utf-8", "replace")


def _read_int(raw: bytes, layout: dict[int, tuple[int, int]], fid: int) -> int:
    offset, size = layout[fid]
    return int.from_bytes(raw[offset:offset + size], "little")


@dataclass
class SavedLocation:
    """One record of ``Locations.fit``, kept byte-for-byte except where edited."""

    raw: bytes
    name: str
    lat: float
    lon: float
    description: str
    icon: int
    layout: dict[int, tuple[int, int]]

    @property
    def code(self) -> str | None:
        """The geocache code, or ``None`` when the record is foreign content.

        Read out of Name, never compared to a coordinate: decided, for caches
        the Name is always uniquely identifiable.
        """

        return self.name if GC_CODE.match(self.name) else None

    @classmethod
    def parse(cls, raw: bytes,
              layout: dict[int, tuple[int, int]]) -> "SavedLocation":
        """Read one record's fields at the offsets this file declares.

        The length is checked because the walk sizes a record from the file's
        own definition; the first five bytes are not checked here, so a record
        whose field 253 the unit did not write as measured still reads and still
        travels, and :class:`LocationsFile` reports the oddity instead.
        """

        if len(raw) != RECORD_SIZE:
            raise FitError(f"record is {len(raw)} bytes, expected {RECORD_SIZE}")
        return cls(
            raw=raw,
            name=_read_string(raw, layout, 0),
            lat=to_degrees(struct.unpack_from("<i", raw, layout[1][0])[0]),
            lon=to_degrees(struct.unpack_from("<i", raw, layout[2][0])[0]),
            description=_read_string(raw, layout, 6),
            icon=_read_int(raw, layout, 3),
            layout=layout,
        )

    @classmethod
    def make(cls, layout: dict[int, tuple[int, int]], name: str, lat: float,
             lon: float, description: str, index: int,
             icon: int = ICON_CACHE) -> "SavedLocation":
        """A record written from scratch: no device record to copy.

        Field by field this is what the unit writes for its own saved
        locations: the five fields whose meaning this app does not touch, 253
        included, take the bytes measured identical in all 20 files
        (:data:`RECORD_DEFAULTS`), field 254 carries the record's position, the
        icon is the cache box, and the Description is cut at the field's size
        never mid-character. This is what lets a unit with an empty
        ``Locations.fit`` be given its first caches.
        """

        record = bytearray(RECORD_SIZE)
        record[0] = RECORD_LOCAL  # the record-type byte of message 29
        # every field this file declares takes the measured default first, at
        # the offset the file gave it, so a layout the unit declares differently
        # than the measured order is still filled at the right offsets
        for fid, (offset, size) in layout.items():
            record[offset:offset + size] = RECORD_DEFAULTS.get(
                fid, b"\x00" * size)
        encoded = name.encode("ascii")
        if len(encoded) > layout[0][1]:
            raise FitError(
                f"name {name!r} does not fit the {layout[0][1]}-byte field")
        for field_id, value in ((254, struct.pack("<H", index)),
                                (3, struct.pack("<H", icon)),
                                (0, _padded(name, layout[0][1], "ascii")),
                                (1, struct.pack("<i", to_semicircles(lat))),
                                (2, struct.pack("<i", to_semicircles(lon))),
                                (6, _padded(description, layout[6][1]))):
            offset, size = layout[field_id]
            record[offset:offset + size] = value
        return cls.parse(bytes(record), layout)

    def edit_to(self, name: str, lat: float, lon: float,
                description: str) -> bytes:
        """Copy this record's bytes and change only the fields understood here.

        Name, latitude, longitude and Description (field 6) change; the icon
        index (field 3) and field 254 are never written: measured on the unit,
        icon values other than the 81 the device writes for itself draw symbols
        the map reserves for its own purposes (an elephant, an airport), and
        the unit renumbers what it absorbs, so a copied record keeps its own
        bytes. Every other byte, including the fields whose meaning is unknown,
        travels from the device's record.
        """

        layout = self.layout
        encoded = name.encode("ascii")
        if len(encoded) > layout[0][1]:
            raise FitError(
                f"name {name!r} does not fit the {layout[0][1]}-byte field")
        record = bytearray(self.raw)
        offset, size = layout[0]
        record[offset:offset + size] = _padded(name, size, "ascii")
        struct.pack_into("<i", record, layout[1][0], to_semicircles(lat))
        struct.pack_into("<i", record, layout[2][0], to_semicircles(lon))
        offset, size = layout[6]
        record[offset:offset + size] = _padded(description, size)
        return bytes(record)


def _header_of(raw: bytes) -> dict:
    if len(raw) < HEADER_SIZE + 2:
        raise FitError("file shorter than a FIT header and trailer")
    return {
        "header_size": raw[0],
        "profile_version": struct.unpack_from("<H", raw, 2)[0] / 1000,
        "data_size": struct.unpack_from("<I", raw, 4)[0],
        "header_crc": struct.unpack_from("<H", raw, 12)[0],
    }


def _problems(raw: bytes) -> list[str]:
    """What is wrong with this file: header length, CRCs, trailer. Empty: fine.

    These are the checks :doc:`AGENTS.md` requires before a plan is built. The
    write path runs the CRC of the whole rendered file again, in
    :meth:`LocationsFile.render_with`, so a file only ever reaches the device if
    both ends agree.
    """

    header = _header_of(raw)
    end = HEADER_SIZE + header["data_size"]
    problems = []
    if header["header_size"] != HEADER_SIZE:
        problems.append(
            f"header declares {header['header_size']} bytes, this app reads the "
            f"{HEADER_SIZE} bytes measured on this unit")
    if len(raw) != end + 2:
        problems.append(
            f"file is {len(raw)} bytes, header says data block ends at {end} "
            "plus a 2-byte trailer"
        )
    if crc16(raw[:12]) != header["header_crc"]:
        problems.append("header_crc does not match the header bytes")
    if end + 2 <= len(raw) and crc16(raw[HEADER_SIZE:end]) != int.from_bytes(
        raw[end:end + 2], "little"
    ):
        problems.append("file trailer does not match the data block")
    return problems


class LocationsFile:
    """A device ``Locations.fit``: header, identity messages, records, trailer."""

    def __init__(self, raw: bytes, path: str | None = None):
        self.raw = raw
        self.path = path
        self.header = _header_of(raw)
        self.problems = _problems(raw)
        end = HEADER_SIZE + self.header["data_size"]
        messages, declared, self.notes = _walk_block(raw[HEADER_SIZE:end])
        self.layout = _layout_from(declared)
        # Every message that is not a saved location stays in the file as it was:
        # the identity messages and their definitions, byte-for-byte, in this
        # file's own order. The message 29 definition is set aside in
        # :attr:`declaration`, which is what lets a run put it back - the unit's
        # empty file has none, and a file this app gives records must carry one -
        # or drop it when the run writes no records at all.
        self.declaration = None
        self.foreign = []
        records = []
        for kind, global_id, raw_message in messages:
            if kind == "definition" and global_id == RECORD_MESSAGE:
                self.declaration = raw_message
                continue
            if kind == "data" and global_id == RECORD_MESSAGE:
                records.append(raw_message)
                continue
            self.foreign.append(raw_message)
        self.records = [SavedLocation.parse(item, self.layout)
                        for item in records]
        odd = sum(1 for item in records
                  if item[:len(RECORD_START)] != RECORD_START)
        if odd:
            self.notes.append(
                f"{odd} saved-location record(s) whose first field is not the "
                f"value this unit writes ({RECORD_TAG}): kept, not guessed at")

    @classmethod
    def read(cls, path: str) -> "LocationsFile":
        try:
            with open(path, "rb") as handle:
                return cls(handle.read(), path)
        except OSError as error:
            raise FitError(f"cannot read {path}: {error}") from error

    def duplicate_names(self) -> list[str]:
        """Names this file holds more than once.

        The table has one row per Name, so a file holding a code twice shows
        fewer rows than it has records: measured none of this unit's files do,
        which is why this is a report and not a repair.
        """

        seen: dict[str, int] = {}
        for record in self.records:
            key = record.code or record.name
            seen[key] = seen.get(key, 0) + 1
        return sorted(name for name, count in seen.items() if count > 1)

    def render_with(self, records: list[SavedLocation]) -> bytes:
        """The bytes of a file carrying ``records`` instead of this one's.

        The header and every message that is not a saved location stay
        byte-identical, because the file must carry this unit's own identity;
        then comes the message 29 definition - this file's own if it had one,
        otherwise the 42 bytes of :func:`record_definition` - and the records,
        and both CRCs are recomputed for the new block. With no records at all
        no definition is emitted: measured, the device's own empty file carries
        none, and this module never sends a definition with nothing under it.
        The self check at the end is the rule the whole app works by - the CRC
        of a correct file, its two CRCs included, is 0 - so bytes that would
        not read back clean never reach the device.
        """

        block = b"".join(self.foreign)
        if records:
            block += (self.declaration if self.declaration is not None
                      else record_definition())
            block += b"".join(record.raw for record in records)
        out = bytearray(self.raw[:HEADER_SIZE])
        struct.pack_into("<I", out, 4, len(block))
        struct.pack_into("<H", out, 12, crc16(bytes(out[:12])))
        out += block
        out += struct.pack("<H", crc16(block))
        if crc16(bytes(out)) != 0:
            raise FitError("internal error: written file fails the CRC self-check")
        return bytes(out)

    def save(self, path: str) -> str:
        """Write this file's own records back to ``path``."""

        with open(path, "wb") as handle:
            handle.write(self.render_with(self.records))
        return path
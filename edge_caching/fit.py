"""Minimal FIT reader and writer for the Edge 1050 saved-locations file.

No Garmin SDK, and nothing copied from it: the facts encoded here were measured
byte by byte on this unit's own ``GARMIN/Locations/Locations.fit`` (see
``AGENTS.md`` for the same record):

* 14-byte header, then the data block, then a 2-byte trailer.
* CRC is CRC-16, reflected, polynomial ``0xA001``, init 0, no final xor.
  ``header_crc`` covers header bytes 0..12, the trailer is the CRC of the whole
  data block written little-endian, and the CRC of the entire file - both CRCs
  included - is ``0x0000``. That last one is the self-check run before every write.
* Saved locations are fixed 121-byte records, message 29, little-endian, laid out
  as in :data:`RECORD_LAYOUT`. The file declares that layout itself: the data
  block opens with definition messages, and :func:`_layout_of` re-reads the one
  for message 29, so a file whose fields do not sit where they were measured
  raises instead of being written into a shape this code does not know.
* A record is modified by copying the device's bytes and overwriting only the
  fields the app knows the meaning of: Name, latitude, longitude and the
  Description (field 6). The icon index (field 3) is parsed and never written -
  measured, other values draw symbols the map uses for its own purposes (an
  elephant, an airport), so a record keeps whatever the device had (81, the
  cache box). Everything else travels untouched.
"""

from __future__ import annotations

import re
import struct
from dataclasses import dataclass

HEADER_SIZE = 14
POLY = 0xA001

#: First five bytes of any saved-location record: FIT record type 29 plus field 253.
RECORD_START = b"\x02" + struct.pack("<I", 1165490472)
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

# A geocache code as it sits in a record's Name: "GC" plus the site's id, 1-7
# characters (GC1 is a real early code, and the code-first rule makes Name the
# code alone). Anything else in Name is foreign content.
GC_CODE = re.compile(r"^GC[0-9A-Z]{1,7}$")

#: Field id -> (offset, size) of a saved-location record, measured on the unit
#: and re-read from the file's own definition message when one is present
#: (:func:`_layout_of`). Message 29 declares itself as 120 field bytes behind
#: the record-type byte, so the record is 121 bytes.
RECORD_LAYOUT = {
    253: (1, 4),     # message tag / time, always 1165490472 in these records
    0: (NAME_OFFSET, NAME_SIZE),     # Name, ASCII zero-padded (the GC code)
    1: (LAT_OFFSET, 4),              # latitude, semicircles (signed)
    2: (LON_OFFSET, 4),              # longitude, semicircles (signed)
    18: (45, 16),                    # 16 uint8s, all 0xFF (unset) on the unit
    254: (61, 2),                    # the record's index: 0..n-1 in the unit's
    #                                      own file; it renumbers what absorbs
    3: (ICON_OFFSET, ICON_SIZE),     # icon index: uint16, 81 (the cache box)
    #                                      parsed, never written (see edit_to)
    4: (65, 2),                      # altitude: 0xFFFF (unset)
    5: (67, 2),                      # unknown uint16: 0xFFFF (unset)
    6: (DESCRIPTION_OFFSET, DESCRIPTION_SIZE),  # Description, zero-padded
    17: (119, 1),                    # enum, 0xFF (unset)
    21: (120, 1),                    # enum, 1 in both measured records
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


def _iter_records(block: bytes):
    """Yield ``(kind, global_id, fields, record)`` for every record in a block.

    A definition message (header bit ``0x40``) names its global message id and
    the ``(id, size, type)`` of each of its fields; a data message has no size
    of its own, so its length comes from the definition that precedes it. That
    is what makes the walk possible.
    """

    defs: dict[int, tuple[int, list[tuple[int, int, int]]]] = {}
    offset = 0
    while offset < len(block):
        start = offset
        head = block[offset]
        local = head & 0x0F
        offset += 1
        fields: list[tuple[int, int, int]] = []
        global_id = -1
        if head & 0x40:
            offset += 1  # reserved byte
            offset += 1  # endianness
            global_id = int.from_bytes(block[offset:offset + 2], "little")
            offset += 2
            count = block[offset]
            offset += 1
            for _ in range(count):
                fields.append((block[offset], block[offset + 1], block[offset + 2]))
                offset += 3
            if head & 0x20:  # developer field definitions follow the normal ones
                count = block[offset]
                offset += 1
                for _ in range(count):
                    fields.append((block[offset], block[offset + 1],
                                   block[offset + 2]))
                    offset += 3
            defs[local] = (global_id, fields)
        else:
            global_id, fields = defs.get(local, (-1, []))
            for _fid, size, _typ in fields:
                offset += size
        yield ("definition" if head & 0x40 else "data", global_id, fields,
               block[start:offset])


def _layout_of(prefix: bytes) -> dict[int, tuple[int, int]]:
    """The saved-location field layout as this file declares it.

    Offsets are counted from the start of the record, the record-type byte
    included. A file that carries no definition for message 29 (a unit with
    zero saved locations) gets the measured layout back; a file whose definition
    puts the fields somewhere else raises, because writing records into a
    layout this code has not seen is exactly what must not happen.
    """

    for _kind, global_id, fields, _record in _iter_records(prefix):
        if global_id != 29 or _kind != "definition":
            continue
        layout: dict[int, tuple[int, int]] = {}
        offset = 1  # the record-type byte
        for fid, size, _typ in fields:
            layout[fid] = (offset, size)
            offset += size
        missing = [fid for fid, size in ((0, NAME_SIZE), (1, 4), (2, 4))
                   if layout.get(fid) != (
                       {0: NAME_OFFSET, 1: LAT_OFFSET, 2: LON_OFFSET}[fid], size)]
        if missing or offset != RECORD_SIZE:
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
        """Read one record's fields at the offsets this file declares."""

        if len(raw) != RECORD_SIZE:
            raise FitError(f"record is {len(raw)} bytes, expected {RECORD_SIZE}")
        if raw[: len(RECORD_START)] != RECORD_START:
            raise FitError("record does not start with the saved-location frame")
        return cls(
            raw=raw,
            name=_read_string(raw, layout, 0),
            lat=to_degrees(struct.unpack_from("<i", raw, layout[1][0])[0]),
            lon=to_degrees(struct.unpack_from("<i", raw, layout[2][0])[0]),
            description=_read_string(raw, layout, 6),
            icon=_read_int(raw, layout, 3),
            layout=layout,
        )

    def edit_to(self, name: str, lat: float, lon: float,
                description: str) -> bytes:
        """Copy this record's bytes and change only the fields understood here.

        Name, latitude, longitude and Description (field 6) change; the icon
        index (field 3) is never written: measured on the unit, values other than
        the 81 the device writes for itself draw symbols the map reserves for its
        own purposes (an elephant, an airport - round 8), so the app leaves that
        field to the record it copies. Every other byte, including the fields
        whose meaning is unknown, travels from the device's record.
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
    :meth:`LocationsFile.render`, so a file only ever reaches the device if both
    ends agree.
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


def _records_of(raw: bytes) -> tuple[bytes, list[bytes], bytes]:
    """Split the data block into (before, records, after).

    The records are found by their frame, and their spacing is checked against
    the measured stride; a different stride means a layout this code does not
    know, so it raises rather than guessing.
    """

    header = _header_of(raw)
    data = raw[HEADER_SIZE:HEADER_SIZE + header["data_size"]]
    first = data.find(RECORD_START)
    if first < 0:
        return data, [], b""
    second = data.find(RECORD_START, first + 1)
    stride = second - first if second > 0 else RECORD_SIZE
    if stride != RECORD_SIZE:
        raise FitError(
            f"records are {stride} bytes apart, not the measured {RECORD_SIZE}; "
            "this file's layout is not the one measured on the unit"
        )
    records: list[bytes] = []
    offset = first
    while data[offset:offset + len(RECORD_START)] == RECORD_START:
        if offset + RECORD_SIZE > len(data):
            break
        records.append(data[offset:offset + RECORD_SIZE])
        offset += RECORD_SIZE
    return data[:first], records, data[offset:]


class LocationsFile:
    """A device ``Locations.fit``: header, identity messages, records, trailer."""

    def __init__(self, raw: bytes, path: str | None = None):
        self.raw = raw
        self.path = path
        self.header = _header_of(raw)
        self.problems = _problems(raw)
        self.prefix, records, self.suffix = _records_of(raw)
        self.layout = _layout_of(self.prefix)
        self.records = [SavedLocation.parse(item, self.layout)
                        for item in records]


    @classmethod
    def read(cls, path: str) -> "LocationsFile":
        try:
            with open(path, "rb") as handle:
                return cls(handle.read(), path)
        except OSError as error:
            raise FitError(f"cannot read {path}: {error}") from error

    def render_with(self, records: list[SavedLocation]) -> bytes:
        """The bytes of this file, carrying ``records`` instead of its own.

        Nothing else moves: the header, the identity messages, the prefix and
        the suffix stay byte-identical, because the file must carry this unit's
        own identity, and both CRCs are recomputed for the new block. The self
        check at the end is the rule the whole app works by - the CRC of a
        correct file, its two CRCs included, is 0 - so bytes that would not read
        back clean never reach the device.
        """

        block = (self.prefix
                 + b"".join(record.raw for record in records)
                 + self.suffix)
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

    def describe(self) -> str:
        """Counts, plus the data block this object would write now."""

        block = (len(self.prefix) + len(self.suffix)
                 + sum(len(record.raw) for record in self.records))
        return (
            f"profile {self.header['profile_version']:.3f}, data block {block} "
            f"bytes, {len(self.records)} saved location(s)"
            + (f"; problems: {'; '.join(self.problems)}" if self.problems else "")
        )

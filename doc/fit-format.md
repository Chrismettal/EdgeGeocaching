# The saved-locations file, and the FIT rules this app follows

Everything here was measured byte by byte on the unit's own
`GARMIN/Locations/Locations.fit`. `edge_caching/fit.py` encodes the same facts.

## Licensing, first

`garmin-fit-sdk` is under Garmin's FIT Protocol License, whose terms forbid
distributing it or any derivative under GPL. So this app **ships no Garmin SDK
and no code derived from it**: it implements the part of the protocol its own
measurements cover - header, the record type a saved location uses, write-back.
A user-installed SDK used as a local diagnostic is permitted and is not a
dependency here.

## File shape

* 14-byte header, then the data block, then a 2-byte trailer.
* CRC is **CRC-16, reflected, polynomial `0xA001`, init 0, no final xor.**
  `header_crc` covers header bytes 0..12; the trailer is the CRC of the whole
  data block, written little-endian; and the CRC of the entire file including
  both CRC values is `0x0000`. That last property is the self-check the app
  runs before every write, and it is what makes a no-SDK writer possible.
* The data block opens with **definition messages**: one per message type the
  file uses, listing every field as id, size and type. A data message carries
  no length of its own: its size is the sum of the field sizes its definition
  gives it, which is why the block is read **message by message** - the reader
  walks it, and every message it is not a saved location (the identity messages
  and their definitions, anything of a type this app does not use) travels back
  out byte for byte in the file's own order. Earlier code located records by
  scanning for the record's first five bytes; that walk stopped at the first
  record whose frame did not match and left everything after it unread, so a
  saved location could sit on the unit and never reach the table. Nothing is
  scanned for now.
* The app re-reads the definition for message 29 and refuses a file that declares
  the fields anywhere other than where they were measured, rather than reading
  records through a layout it has not seen. A unit with no saved locations at
  all declares no message 29 (its `Locations.fit` is 110 bytes and holds only
  the file identity messages), and a file this app writes follows the same
  rule in both directions: **with records it carries that definition, with
  none it carries nothing under it.** The definition is the unit's own 42
  bytes, reproduced from the field list measured on the unit, so a file this
  app makes for an empty unit is the shape the unit itself writes.
* The header and the `FILE` / `FILE_CREATOR` identity messages carry the unit's
  identity (product 4440, `garmin_product` `edge_1050`, `type` 8,
  `manufacturer` `garmin`, `software_version` 3322 - the firmware). A written
  file copies them from the device's own file; they are never invented.

## Saved locations: message 29

A fixed **121-byte** record: FIT record-type byte `0x02` plus 120 field bytes,
little-endian. Offsets below are counted from the record start, the type byte
included.

| Field | Offset | Size | Meaning |
| --- | --- | --- | --- |
| 253 | 1 | u32 | record tag, always `1165490472` in these records |
| 0 | 5 | 32 bytes | **Name**: the geocache code, ASCII zero-padded |
| 1 | 37 | s32 | latitude, semicircles: `round(deg * 2**31 / 180)` |
| 2 | 41 | s32 | longitude, same |
| 18 | 45 | 16 bytes | unset (`0xFF` throughout) |
| 254 | 61 | u16 | the record's index in the file (0, 1, 2 … in file order) |
| 3 | 63 | u16 | **icon index**: `81` is the cache box the unit writes for itself |
| 4 | 65 | u16 | unset (`0xFFFF`): the altitude slot |
| 5 | 67 | u16 | unset (`0xFFFF`), meaning unknown |
| 6 | 69 | 50 bytes | **Description**: shown on the unit as *Comments*, UTF-8 zero-padded |
| 17 | 119 | u8 | `0xFF` |
| 21 | 120 | u8 | `1` |

The Name field is **32 bytes** on the wire - the figure circulating in forum
posts, 15, is wrong - which is why the cache name does not fit in Name and the
app puts the code there instead. Fields 4, 5, 17, 21 and the sixteen bytes of
field 18 are still unexplained; they are emitted as measured, and no value is
invented for them.

## What the app writes

* A record the unit already holds is **copied and edited**: Name, latitude,
  longitude and Description (field 6) are overwritten and every other byte
  travels from the device's record.
* A record the unit does not hold is **written from scratch** at the measured
  layout, and the file it goes into is given the definition message
  :func:`edge_caching.fit.record_definition` reproduces. Nothing in such a
  record is invented: the fields this app has no meaning for carry the bytes
  measured identical in every `Locations.fit` read from this unit - field 253
  `1165490472`, field 18 sixteen `0xFF`, fields 4, 5 and 17 `0xFF`, field 21
  `1` - and requiring a record to copy first meant a unit with nothing saved
  could never be given its first caches.
* Field 3 (the icon): a copied record keeps whatever it had; a record written
  from scratch has to carry something, and it carries the **81** the unit
  writes for its own caches. Values other than that draw symbols the map
  reserves for its own purposes - a probe pushed 0, 1, 2, 4, 8, 16, 32 and 80
  and the map drew an elephant, an airport and others - so the app never
  re-points that field of a record it took from the unit.
* Description is UTF-8 in 50 bytes; long cache names are cut at the byte edge
  and never mid-character. Matching never reads this field.
* Field 254 is **never rewritten**. A record copied from the unit keeps its
  own bytes there, even when the row ends up elsewhere in the file, which
  means a written file can repeat an index or leave a gap in it. Measured: the
  unit absorbed the app's own files whose records all carried `0` there
  without complaint, and it renumbers the field to its own order when it
  indexes the file, so nothing downstream reads it.

## What the file looks like after a push

Do not compare the pushed file with the one read back afterwards: the unit
re-orders the records and renumbers field 254, so the two differ in checksum
while holding the same records. Compare by code set. Object ids are reused
across boots too.

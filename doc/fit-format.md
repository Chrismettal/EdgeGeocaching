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
  file uses, listing every field as id, size and type. The app re-reads the one
  for message 29 and refuses a file that declares the fields anywhere other
  than where they were measured, rather than writing into a layout it has not
  seen. A unit with no saved locations at all declares no message 29 (its
  `Locations.fit` is 110 bytes and holds only the file identity messages).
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

* New records are **copies of a record from the device's own file** with only
  Name, latitude, longitude and Description overwritten, so the bytes it emits
  are known-accepted bytes. The app refuses to invent record bytes.
* Field 3 (the icon) is parsed for reports and **never written**: a probe that
  pushed 0, 1, 2, 4, 8, 16, 32 and 80 drew different map symbols, including an
  elephant and an airport, so re-using those values for caches would falsify
  the map. A record keeps the value it was copied with.
* Description is UTF-8 in 50 bytes; long cache names are cut at the byte edge
  and never mid-character. Matching never reads this field.
* Field 254 is the record's position; the unit renumbers it in its own order
  when it takes a file, so the app never relies on ids surviving.

## What the file looks like after a push

Do not compare the pushed file with the one read back afterwards: the unit
re-orders the records and renumbers field 254, so the two differ in checksum
while holding the same records. Compare by code set. Object ids are reused
across boots too.

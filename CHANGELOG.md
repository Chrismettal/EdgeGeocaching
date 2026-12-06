 # Changelog
All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.1.0]

### Added
- `edge_caching/fit.py`: a FIT reader and writer for `GARMIN/Locations/Locations.fit`,
  with no Garmin SDK and nothing derived from it - the header, the saved-location
  records and the CRC-16 scheme used here were measured on the unit. The record
  layout is re-read from the file's own definition message, so a message 29 that
  does not match the measured layout is refused instead of being written blind.
  Description (field 6, 50 bytes) and the icon index (field 3) are understood:
  added and re-pointed records carry the cache name in the Description, and every
  other field travels from the device's record unchanged.
- `edge_caching/pocketquery.py`: reads pocket query GPX (and the `-wpts.gpx` companion)
  through their namespaces; archived and unavailable caches are marked, not pushed.
- `edge_caching/sync.py`: the reconciliation. Plan by geocache code - add, re-point,
  keep, drop, foreign entries kept, parking points reported - and a rewrite that copies
  a record from the device's own file instead of inventing bytes. Above 100 saved
  locations the app refuses and says so.
- `edge_caching/device.py`: the MTP layer over the system's libmtp through `ctypes`:
  uncached connect, storage and folder ids read from the device, download, upload into
  the `GARMIN/NewFiles` inbox, delete.
- `edge_caching/gui.py`, `edge_caching/__main__.py`, `pyproject.toml`: the tkinter plan
  pane that holds the confirmation gate, `python -m edge_caching`, and packaging
  with no runtime dependency.
- Tests: FIT, pocket query, planning and controller suites (43 tests). Pocket-query
  samples and device dumps are read in place and skip cleanly when missing; no test
  touches a device.

### Verified
- The whole 20-cache sample pocket query was pushed to a real Edge 1050 with this code
  and read back from the inbox byte for byte (`Locations.fit`, 2572 bytes). The device
  absorbs that file at its next boot; unplugging is the last step.
- Whether the inbox file **replaces** or merges into `GARMIN/Locations/Locations.fit`
  was measured: it **merges**. An 8-record file with codes disjoint from the 20
  on the unit was followed by 28 saved locations, and the device's own file then
  held 28 records, so a whole-file rewrite cannot delete a stale entry. The
  removal test is staged in the inbox (the device's own 8 records, byte for
  byte, as the whole file): 8 saved locations after the next unplug means
  omission deletes after all, 28 means the merge is keyed by code and the sync
  model needs another route, 36 means the device appends without dedupe.

## [0.0.1]

### Added
- nothing
  
### Changed
- nothing

### Deprecated
- nothing

### Removed
- nothing
  
### Fixed
- nothing
  
### Security
- nothing
  
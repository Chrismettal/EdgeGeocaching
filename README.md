# Edge Caching

Geocaching on the Garmin Edge 1050 from Linux: pocket queries in, saved locations out, over a
direct USB (MTP) connection.

[![License: GPLv3](https://img.shields.io/badge/license-GPLv3-red?style=flat-square)](https://www.gnu.org/licenses/gpl-3.0.html)
[![Donations: Coffee](https://img.shields.io/badge/donations-Coffee-brown?style=flat-square)](https://github.com/Chrismettal#donations)

## Table of contents <!-- omit in toc -->

- [Edge Caching](#edge-caching)
  - [Concept](#concept)
  - [Requirements](#requirements)
  - [Running it](#running-it)
  - [What the app does](#what-the-app-does)
  - [Known limits](#known-limits)
  - [Development](#development)
  - [Donations](#donations)
  - [TODO list](#todo-list)
  - [License](#license)

## Concept

A Python GUI app that takes a Groundspeak `.loc` cache list and reconciles it
against what is on the Edge 1050, keyed by geocache code. The window is one
**editable table** - the device's saved locations and the caches you loaded,
side by side, with a tick box per row - and nothing is written to the device
until that table has been looked at and you have said yes.

The Edge exposes no mountable filesystem, so every file operation goes through
the device's transfer protocol (MTP). The saved locations all live in one file
on the unit, `GARMIN/Locations/Locations.fit`, and the app rewrites that whole
file: the table is the desired state, the device file is the current state.

## Requirements

- Python 3.11 or newer (developed on 3.14), with tkinter.
- libmtp (1.1.23 on the development host) installed as a system library; it is reached
  through `ctypes`. No Python packages are required, and no Garmin SDK is used or shipped.
- The Edge plugged into this machine with its USB cable. The unit must be in MTP mode;
  if the KDE desktop's MTP service is holding the device, the app says so and asks you to
  deal with it - it never stops anything for you.

## Running it

```sh
python3 -m edge_caching --cache-list "/path/my caches.loc"
```

`--cache-list` only preloads the file; there is no headless apply, because
the confirmation gate is part of the GUI. In the window: **Cache list** (the
file dialog offers `.loc` - load as many as you want, they accumulate into the
table), **Read device**, then **Apply**; there is no separate Plan button,
because the table *is* the plan. Click the tick-box column to change a row's
mind. **Restore backup** picks a file from the app's backup store
(`~/.local/share/edge-caching`, the newest 10 device files) and sends it back
the same way.

Apply deletes `GARMIN/Locations/Locations.fit` on the device and then writes the
new file to `GARMIN/NewFiles/Locations.fit`: the device refuses uploads inside
`GARMIN/Locations`, and measured on the unit the inbox file **merges** into what
is there, so a rewrite alone cannot remove anything. The delete is verified before
anything is sent, and the unit takes the inbox file as the whole file at its next
boot. So the last step is physical: unplug the Edge, plug it back in, read it
again. Never reconnect automatically while waiting for that: reading the unit
seconds after a replug has crashed it.

## What the app does

- Reads the `.loc` cache list: the geocache code is the `id` attribute of
  `<name>`, the cache name is that element's text, the point is `<coord lat
  lon>`; type, link, difficulty, terrain and container are read and ignored.
  A `.gpx` pocket query is refused - its root element is not `<loc>` - and the
  `-wpts.gpx` companion is not part of this app at all.
- Matches device entries by geocache code, never by display name and never by
  coordinates. A saved location's Name is the code (`GC8W5EP`); the whole
  `<cache name> by <uploader>` string goes into Description.
- Shows the whole thing as a **table**, one row per geocache code: blue stays
  as it is, green goes in as new, red is out of the file. Each row has a tick
  box, and one click both ways - uncheck a row the device holds and it is
  deleted, uncheck a row only a loaded list holds and it is never written.
  Absence from a list deletes nothing: only a ticked-off row does. Load
  several `.loc` files and they accumulate; if two of them name the same
  code, the one you loaded last wins and the row says which file its values
  came from. Foreign device records (a Name that is not a GC code) get a
  row and a box too: kept unless you tick them off. Entries in a list
  without a GC code - parking or reference pseudo-codes - are reported in
  the debug box and are never rows.
- Apply's confirmation says **"This will delete x, keep y, and add z
  locations to your device"**, names the rows it deletes, and states the
  route: the device's own `Locations.fit` is deleted before the new file is
  sent, because measured on the unit the inbox file merges, so leaving a
  record out of it would delete nothing.
- Refuses above 100 saved locations, and refuses to invent record bytes: new
  records are copies of a record from the device's own file with only Name,
  latitude, longitude and the Description changed. A code that is in both
  files is rewritten from the list, so a point that moved on geocaching.com
  and a Comment that was never written both land.
- Re-checks what it wrote - the candidate file is re-parsed and its CRC self-check
  re-run - before anything is offered to the device.
- Refuses a run that changes nothing: when the file the plan would write is
  byte-identical to the file the unit holds, Apply says it is already in sync
  and no session opens on the device.
- Keeps a backup before it replaces anything: the whole `Locations.fit` the unit
  held is copied to `~/.local/share/edge-caching`, newest 10 kept, and **Restore
  backup** sends one back through the same delete-then-push route. A previous set
  of saved locations can only come back as a whole file, never as an undo.
- Ends at the push: the pane then says unplug the Edge and finish. The app does
  not read the unit back to confirm the boot took the file, because the file it
  sent is the one it checked before sending.

## Known limits

- A `.loc` cache list says nothing about **archived or unavailable** caches -
  only the GPX form carried that - so every cache in the file is pushed.
  Filtering happens when the file is made.
- The Comment is a 50-byte field and the list's name is `<cache name> by
  <uploader>`: the longest of those are cut at the field's edge, never in the
  middle of a character. A re-push of a list the unit already holds still
  rewrites those records, because the Comment and the point are taken from the
  list - only a file that would come out byte-identical is refused.
- Multi-cache and mystery-cache locations are not handled yet; they need their
  own naming rule (`-1`/`-2`, `-S`).
- The 100-location refusal is the cap in force by decision: 100 saved locations
  are what this app works with, and the device's real ceiling is deliberately
  left unmeasured. Do not raise the number without a measurement, and do not
  call 100 the device's limit - it is policy.
- Windows support is deferred; the transport is Linux libmtp.
- What the Edge shows is measured now: a saved location appears in its list as
  the code, and the cache name written into the record's Description (field 6)
  shows as the entry's **Comments**. Matching never depends on either: it reads
  the code from the Name field.
- The map icon is not configurable and the app does not touch it: measured on
  the unit, other values of field 3 draw symbols the map reserves for its own
  purposes (an elephant, an airport), so records keep the value the device
  writes for itself (81, the cache box).
- `AGENTS.md` lists the open questions and the measurements this code is written
  against. The full spec and decision record live in the project's reference directory
  (outside this repository), resolved from `EDGE_CACHING_REFERENCE` in `.env.local`.

## Development

```sh
python3 -m pytest -q
```

Tests read the cache lists (`.loc`) from the reference directory and the device dumps
from `_gitignored/device-run/`; both skip cleanly when the file is missing or short, so a
fresh clone runs with the FIT and planning tests only after a device run has been done.
No test connects to a device.

## Donations

**If you like my work please consider [supporting me](https://github.com/Chrismettal#donations)!**

## TODO list

Deferred work, not open bugs:

- Only **traditional caches** are handled today. The cache type is read from
  the list (`<type>Geocache</type>`) but not used, so a multi or mystery cache
  goes in at its declared point under the plain geocache code. Their locations
  need their own naming rule (`-1`/`-2` per location, `-S` for a solved mystery
  point) and a plan that reports them instead of pushing one point silently.
- Windows support: the transport is Linux libmtp; the device layer keeps the code
  portable, nothing else is written for Windows.
- A richer GUI than tkinter (the table is a `ttk.Treeview` today: sorting, wider
  columns and keyboard toggling want a real toolkit), and a headless apply gate
  once the tkinter table round shows what such a gate has to accept.

## License

This work is licensed under a <a rel="GPLlicense" href="https://www.gnu.org/licenses/gpl-3.0.html">GNU GPLv3 License</a>.

 <a rel="GPLlicense" href="https://www.gnu.org/licenses/gpl-3.0.html"><img alt="GPLv3" style="border-width:0" src="https://www.gnu.org/graphics/gplv3-or-later.png" /></a><br />

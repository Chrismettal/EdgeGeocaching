# Edge Caching

Put your geocaching.com cache list onto a Garmin Edge 1050 as **saved locations**
without Garmin Express. You plug the unit into this machine, the app shows you
one table of what is on the unit and what is in your list, and it writes only
what you agree to.

[![License: GPLv3](https://img.shields.io/badge/license-GPLv3-red?style=flat-square)](https://www.gnu.org/licenses/gpl-3.0.html)
[![Donations: Coffee](https://img.shields.io/badge/donations-Coffee-brown?style=flat-square)](https://github.com/Chrismettal#donations)

## What you need

* Python 3.11 or newer, with tkinter.
* libmtp installed as a system library - it carries the bytes to the unit.
* The Edge plugged in with its USB cable.

## Running it

```sh
python3 -m edge_caching --cache-list "/path/my caches.loc"
```

The window has four buttons:

| Button | What it does |
| --- | --- |
| **Cache list** | pick a `.loc` file - load as many as you like, they pile up into the same table |
| **Read device** | read the saved locations the Edge holds now |
| **Apply** | write the table to the device, after asking you |
| **Restore backup** | put one of the app's own stored device files back |

## The table is the plan

One row per geocache code, in one place: the unit's rows and your lists' rows
side by side. The colour says what will happen - **blue** stays as it is,
**green** goes in as new, **red** leaves. The first column is a tick box, **Keep**,
and one click works both ways: uncheck a row the unit holds and it is deleted
from the device, uncheck a row only your list holds and it is never written.

**Being absent from a list deletes nothing.** A short list can not quietly drop
the saved locations you already have; only a row you ticked off does. When
two lists name the same cache, the one you loaded last wins, and the row
says which file it came from.

Apply asks you once: **"This will delete x, keep y, and add z locations to
your device"**. The detail - the rows it will delete, and the route it takes -
is printed under the table.

## What happens when you apply

1. The file the unit holds is copied to the app's backup store
   (`~/.local/share/edge-caching`), newest 10 kept.
2. The unit's saved-locations file is deleted, and the delete is checked before
   anything else is sent.
3. The new file is sent to the inbox the unit accepts, `GARMIN/NewFiles`.
4. **Unplug the Edge and plug it back in**: that is when the device takes the
   file. The app does not do this for you and never reconnects on its own.

Step 2 comes before step 3 because sending alone only *adds*: measured on this
unit, records you leave out of the sent file survive, so the delete is what
makes a red row disappear. After one unplug the saved-locations screen showed
exactly the new list.

Two things the app refuses instead of doing: a run whose file would be
identical to the one already on the unit ("already in sync", so it does not
cost you an unplug for nothing), and more than **100** saved locations, which
is a decision this app works to and not a limit measured on the device.

## What lands on the unit

Each cache becomes one saved location named by its **geocache code** (`GC8W5EP`)
- the cache name and its uploader go in the comment field the Edge shows you
- with the point from your list. Cache lists are matched by code only, never by
name and never by coordinates, so a cache that moved on geocaching.com is
found and re-pointed, and re-pushing a list rewrites those records.

## Details

* [doc/how-it-works.md](doc/how-it-works.md) - the list format, the table rules,
  what is refused and why
* [doc/fit-format.md](doc/fit-format.md) - the saved-locations file itself, and
  the rules this app follows when writing it
* [doc/device-mtp-notes.md](doc/device-mtp-notes.md) - what was measured on the
  unit over MTP, folder by folder
* [doc/development.md](doc/development.md) - environment, doing a device run,
  deferred work
* [doc/design-diagram.svg](doc/design-diagram.svg) and
  [doc/sync-flow.svg](doc/sync-flow.svg) - how the parts fit, and the write
  sequence
* [AGENTS.md](AGENTS.md) - the decision record: what is decided, what is measured,
  what is still open

## Donations

**If you like my work please consider [supporting me](https://github.com/Chrismettal#donations)!**

## License

This work is licensed under a <a rel="GPLlicense" href="https://www.gnu.org/licenses/gpl-3.0.html">GNU GPLv3 License</a>.

 <a rel="GPLlicense" href="https://www.gnu.org/licenses/gpl-3.0.html"><img alt="GPLv3" style="border-width:0" src="https://www.gnu.org/graphics/gplv3-or-later.png" /></a><br />

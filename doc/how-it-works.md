# How the app works

Written for someone using the app, not editing it. The design decisions behind
each rule are recorded in [`../AGENTS.md`](../AGENTS.md); the measured device
behaviour they rest on is in [`device-mtp-notes.md`](device-mtp-notes.md) and
[`fit-format.md`](fit-format.md).

## Input: a `.loc` list or a `.gpx` pocket query

Both shapes geocaching.com hands you are read, in one go or in several: the
`.loc` list and the `.gpx` pocket query, plus the `.gpx` file the site writes
when you download one cache by itself. The format is decided by the file's
**own root element** - `<loc>` or `<gpx>` - never by the file name, so a pocket
query you renamed still loads and a file that is not a cache list is refused
with the root it actually had.

From a `.loc` `<waypoint>`:

* the **geocache code** is the `id` attribute of `<name>`;
* the **cache name** is that element's text (CDATA, with a trailing newline that
  is stripped);
* the **point** is `<coord lat="…" lon="…">`, decimal degrees;
* `<type>`, `<link>`, `<difficulty>`, `<terrain>` and `<container>` are read
  and ignored, so today a multi or mystery cache goes in at its declared point.

From a `.gpx` `<wpt>`:

* the **geocache code** is the `<name>` element, not an attribute of it;
  `<urlname>` carries the cache name and is never used to match;
* the **point** is the `lat`/`lon` attributes of `<wpt>`;
* the **cache name and its uploader** sit one level deeper, inside
  `<groundspeak:cache>`: `<groundspeak:name>` and `<groundspeak:owner>`, joined
  as `<cache name> by <uploader>` - the same string the `.loc` file writes, so
  the saved location's Comment does not change when the same cache arrives from
  the other format (measured against a pocket query and its `.loc` twin: 18 of
  20 identical, the exceptions being double spaces the site itself writes
  differently in the two exports);
* `available` and `archived` exist only in `.gpx` and are **read and ignored**:
  an archived cache loads exactly like a live one, and you filter when you make
  the file;
* descriptions, hints, answers, log entries and travel bugs are never read at
  all, so no third-party text reaches the device beyond the cache name and
  its uploader.

A file whose root is neither element is refused. A waypoint that is not a
geocache - the parking and reference pseudo-codes (`PKxxxxx`, `R0xxxxx`), and
the answer point a mystery download carries (`AB1D5TR`) - is counted, named on
the status line, and never becomes a row; the companion `<query>-wpts.gpx` file
holds only those, so picking it by mistake gets a refusal that says what it
found. A file with no geocache code in it at all is refused before any plan
exists.

Several files accumulate into one table: the picker lets you click several at
once, and **Import List** can be pressed again, so a pocket query, a short
`.loc` list and one interesting download end up in the same plan. Where two
files carry the same code the **later load wins** and the row names the file
its values came from.

## Identity: the geocache code, nothing else

Each saved location on the unit is matched by its code and by nothing else:
not the display name, not the coordinates. The code is stored as the record's
**Name** field (`GC8W5EP`), so matching reads the identity straight out of the
device's own bytes. Coordinates are never compared - a pocket query's `.gpx` writes 6 decimal
degrees where a `.loc` writes up to 15, and even the file's own 6 decimals sit
up to 5 semicircles (~2 cm) off the unit's records, so they could not have
carried an identity anyway.

A code that is both on the unit and in your list is **rewritten from the list**:
Name, latitude, longitude and Comment all come from the file. That is why
re-pushing a list you already pushed is not "already in sync": the values are
replaced even when they look the same.

The full `<cache name> by <uploader>` string is written into the record's
Description, which the Edge shows as the entry's **Comments**. It is a 50-byte
field, so long names are cut at the field's edge and never in the middle of a
character. The map icon is not touched: the value the device writes for
itself is kept, because the other values draw symbols the map reserves
(an elephant, an airport).

## The table, and the one box that works both ways

The window is a table, one row per geocache code, plus one row per device
record that carries no code (your own points, put there some other way):

| Colour | Meaning |
| --- | --- |
| cyan | stays on the device |
| green | goes in as new |
| red | out of the file: a deletion, or a withheld row |

The first column is **Keep**, and one click in it moves either way:

* uncheck a **cyan** row - that saved location is deleted from the unit;
* uncheck a **green** row - that cache is never written.

Being absent from a loaded list deletes nothing. That is the point of the
table: a short list cannot quietly drop the saved locations you already have.

You may load several lists in one session; they accumulate into one table and
one desired state. Where two lists carry the same code, the list you loaded
last wins, and the row's **From** column says which file its values came
from. Rows show the code, cache name, latitude, longitude and source file;
the column widths are measured against their content on every redraw.

## Saving one saved location back out as a `.gpx`

A row of the table can be written **out** as a file of its own: right-click the
row, and the menu that stays on screen offers that one file; clicking its item
makes the desktop's own tool open a **save dialog** with this app's file name
already typed in, and one file appears where the user points. This
is the only export the window has, and it is deliberately one row at a time:
a whole folder of files made by a single click nobody looked at is exactly
what the Keep box exists to prevent, so there is no "export the table" button
and no count promised.

The file is shaped like geocaching.com's own individual-cache download, and
carries only what the device actually holds: the point, the geocache code, and
the Comments text split back into cache name and uploader. No cache type,
difficulty, terrain, container, description, hint or log entry is written -
this app never reads any of those, so the export would be inventing them.
Coordinates are written with the six decimals every `.gpx` this app reads
carries, which is the site's own rounding: ~2 cm, and the reason coordinates
carry no identity here anyway (see [fit-format.md](fit-format.md)).

* **The menu stays up** until a click on its one item takes it: right-click
  posts it, a click on the item picks it, a click anywhere else in the window
  closes it and saves nothing, and **Escape** closes it too. It appears when
  the right button comes *up*, not while it is held, and it is not tied to
  the held button at all: a Tk menu posted outside Tk's own popup route is
  unposted by the first button release that lands on it (`menu.tcl` binds
  `<ButtonRelease>` on every menu), which is what made an earlier version of
  this show a menu that vanished the moment the click finished.
* **The dialog is a save dialog with the name pre-filled** - decided this
  round, after the folder chooser was tried and found too coarse: the file
  name belongs with the place. It starts at
  `<code> - <cache name>.gpx`, so accepting that suggestion costs one click,
  and typing another name stays free. The dialog opens in the folder the
  last file of **this run** went to, which **Clear** or a detected unplug
  forgets along with the table, and a remembered folder that is no longer
  there falls back to the home directory. A typed name holding no `.` gets
  `.gpx` added on write (`gpx._with_extension`, one home for that rule), and
  an extension the user typed stays as typed.
* **The file name is `<code> - <cache name>.gpx`** - the code first, because
  it is the identity and two files can never collide, and the cache name after
  it, because a folder of bare codes is unreadable. Umlauts and spaces survive;
  a `/` and the characters that make a file a shell's problem become `-`, and
  a name longer than 80 characters is cut for the file name only - the full
  text is always inside the file.
* **An existing file of that name is replaced**, and the status line says so,
  because the point of the export is to refresh a file you already keep.
* **The file holds what the unit holds**, not what a loaded list would have
  rewritten: the read's own Name, point and Comments. A row that only a list
  names cannot be exported - the file it came from is already in your hands -
  and its menu item is grey instead.
* The export opens **no session on the device** and touches nothing on it, so
  it is available whenever the table has rows: after a read, and still in
  `List sent, unplug Edge`.
* Reading the file back with **Import List** gives the same code, the same
  point and byte-identical Comment text - that round trip is how the shape was
  checked, over every record of every device file kept on the development
  host. Two caveats come out of it, both about what GPX can hold: a Description
  with spaces at either end comes back stripped, because every GPX reader
  trims element text, and a device row whose Name is not a geocache code
  exports fine (the point is worth keeping) but re-imports as a point this app
  refuses to make a row from, since it never guesses a code.

## Confirmation, and what Apply says

Nothing is written to the device until the table has been looked at and you
have said yes. Apply asks one question, in one sentence:

> This will delete x, keep y, and add z locations to your device

with the withheld rows called out. The window shows no per-row list of what
will be deleted and says nothing about the write route: the table shows which
rows are red, and the route is written up in this section and in
[`device-mtp-notes.md`](device-mtp-notes.md). What the app last did - a read,
an imported list, a refusal - is the one line under the buttons, replaced by
the next action.

The question itself, the two file pickers and the **save dialog** the `.gpx`
export opens are drawn by **your desktop's own dialog tool** - `kdialog` on
KDE, `zenity` on GNOME - so they look like the rest of your desktop and follow
its theme; tkinter's dialog is only the fallback when neither is installed.
Before a tool is used, the app asks it which options that version has
(`kdialog --help`, `zenity --help-file-selection`), and a tool without the
option this dialog needs is passed over for the next one: an option a tool
does not know makes it exit at once with a complaint nobody would see, and
the app would read that as a cancel. Closing a dialog without choosing reads
as "no" - or "no file chosen" - on the status line, never as an error.

## Run refused rather than run

* **Before the unit has been read.** **Import List**, **Apply** and **Restore
  backup** are greyed out until **Read from Edge** has been used, so no list is
  ever planned against a device nobody looked at; the label at the right of the
  button row says which state the window is in - `Connecting..` while a read
  is running (amber), `Connected` once it has succeeded. After a send every
  button goes grey and that label reads `List sent, unplug Edge`: re-reading
  the unit before its boot has indexed the sent file is the replug hazard
  measured in [`device-mtp-notes.md`](device-mtp-notes.md). Once the Edge has
  left the bus the window resets itself: the table is cleared, the label is back
  to `Not connected - Read required` and only **Read from Edge** is live again,
  which is exactly the state a fresh start leaves - nothing this session
  remembered is kept, so the next read cannot stack onto the table that was just
  sent. **Clear** is the manual way to the same state: it is never greyed out,
  not even in `List sent, unplug Edge`, asks no confirmation, and opens nothing
  on the device - it only empties the window, and in the sent state it stops
  the wait for the unplug too. A read that fails
  takes the buttons and the label back to `Not connected - Read required`.
* **Already in sync.** If the file this table would write is byte-identical to
  the file the unit holds, Apply says so and opens no session on the device:
  it would still delete the unit's file and cost you an unplug for no effect.
* **Capacity.** Above **100** checked rows the app refuses and says so. 100
  is a decision, not a measured device limit - see `../AGENTS.md` before
  changing it.
* **A file that does not add up.** A device file whose length, header CRC or
  trailer does not check out is refused before a plan is built. The candidate
  file is rendered, re-parsed and CRC-checked again before it is offered.
* **No geocache code in the list**, and the pseudo-codes above.

Nothing is refused for the unit having **no saved location to copy a record
from**: a record this app needs and the unit does not have is written from the
measured layout, and the file gets the definition message for it - the unit's
own bytes, reproduced rather than invented. So a unit whose
`Locations.fit` is empty - the 110-byte file a fresh Edge holds - can be given
its first caches, and the whole list can be pushed to a unit that never had
one. The read gate above is unaffected: Apply still requires a **Read from
Edge** first, so a plan is always made against the file the unit really holds.

## Apply, and the unplug that finishes it

See [the flow diagram](sync-flow.svg) for the shape; the three steps are:

1. delete `GARMIN/Locations/Locations.fit` on the unit, and verify the folder
   no longer holds that name before anything is sent;
2. send the table's file as `GARMIN/NewFiles/Locations.fit`, the inbox the
   unit accepts;
3. unplug the Edge: the device indexes the inbox file at that boot.

The delete comes first because the inbox file **merges** into what is on the
unit: without the delete, leaving a record out of the file would remove nothing
and a red row would survive. That route was verified end to end on the unit -
after an Apply the saved-locations screen showed exactly the new list.

The app never reconnects to the unit on its own, and nothing watches or
re-reads it on a timer: reading the unit seconds after a replug has crashed
the Edge. One explicit session per button press. After the push the run simply
ends - the file sent is the file that was checked before sending, and the
device is not read back to confirm the boot.

When a send fails, the one status line carries what the next step needs:
the byte count the app offered and the local file it kept, libmtp's own
error stack, what the inbox held when it was listed again inside the same
session, and - since the delete already happened - the name of the backup to
send back with **Restore backup**. A send that looks fine is checked the same
way: if the inbox no longer holds `Locations.fit`, or holds it at a different
length than the bytes sent, the line says so. To see libmtp's own trace of a
refused command, start the app from a terminal with
`EDGE_CACHING_MTP_DEBUG=1` in the environment. The details, and what is still
unexplained about a refused publish, are in
[device-mtp-notes.md](device-mtp-notes.md).

A read reports the file it read the same way: its byte size, and anything the
reader had to leave out. A device file holding one Name twice collapses to one
row - the table has one row per geocache code - so the line says when the file
held more records than the table has rows, rather than letting a saved location
disappear from the screen without a word.

## Backups

Before Apply replaces anything, the whole `Locations.fit` the unit held is
copied to the app's own store, `~/.local/share/edge-caching` (or
`$XDG_DATA_HOME`/edge-caching if that is set):

```text
2026-12-06-1510-before-20caches.fit
```

The names sort by time, at most 10 are kept and the oldest is dropped; only
names this app wrote are ever deleted. **Restore backup** sends a stored file
back through the same delete-then-push route, verbatim: a backup is a whole
file, so a previous set of saved locations comes back whole, never as an
undo. Restoring backs up what is on the unit first.

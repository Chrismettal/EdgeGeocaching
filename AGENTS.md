# AGENTS.md

Read this file before doing anything else in this repository. It applies to every agent
working here, including subagents.

## What this repository is

The implementation of **Edge Caching**: a Python GUI app that takes a Groundspeak
cache list downloaded from geocaching.com - a `*.loc` list, a `*.gpx` pocket
query, or the `*.gpx` file the site writes for a single cache - and reconciles
it against the saved locations stored on a Garmin Edge 1050, connected directly
over USB (MTP). No Garmin Express, no local state file or database - the desired
state is the cache list, the current state is what is on the device.

## The reference directory (authoritative)

The path is machine-specific, so it is not written in this file. Set it in your
own shell before working here:

    EDGE_CACHING_REFERENCE=/absolute/path/to/Edge Caching   # this machine only

Everything below means "inside `$EDGE_CACHING_REFERENCE`". Nothing in this
repository reads that variable - no code, no config file, no test looks it up
- it exists for the agent alone, and its value never enters a published file.

That directory is outside the repository. It holds the spec, the research behind it, the
decision record, sample input files, and everything that is personal about the environment
(host names, paths, accounts, device details). That material stays there. Do not move it into
this repository and do not copy its contents into files that are intended to be published.

### How to use it

1. Start with `README.md` and `spec.md`. `spec.md` is the committed design and the path
   forward. It is the source of truth for what to build.
2. `notes/qa-round-N.md` is the decision record. Read the highest-numbered round first, then
   the earlier ones, to understand why the current path was chosen before proposing changes to
   it.
3. `background/` and `background/research/` are research and options that were **not**
   chosen. Use them for context and for the later stages (Connect IQ app, live geocaching,
   API keys). Never implement from `background/` as if it were the spec.
4. `Example Query/` holds real pocket query samples: `.gpx`, `-wpts.gpx` and the
   `.loc` lists. `Ahrtalbahn.loc` among them is the list this repository used to
   ship as `tests/fixtures/Ahrtalbahn.loc`; that fixture is **gone with the test
   suite** (see the No test suite bullet), so nothing here ships a cache list and
   the reference directory's copies are for understanding the input format only.
   Do not publish their contents without an explicit decision
   - the GPX carries third-party descriptions, hints and log entries, and the
   near-home lists say where the user lives. The reference directory
   may sit on a network mount: sanity-check a file before reading it, and
   treat a missing one as normal, not as something to fix.

5. `scripts/` holds draft helper scripts written in the reference workspace. Real code lives
   in this repository; do not treat the drafts as final.
6. When something new is decided: if it concerns this repository and its code, record it
   here in `AGENTS.md`. If it is agent-only overarching context, or anything personal about
   the environment, record it in the reference directory instead.

## Decisions in force for this repository

- Stack: Python 3. The GUI is part of the first round; it is not deferred behind a CLI.
  tkinter for now, with a richer toolkit expected later. No headless apply gate yet:
  the plan/confirm step lives in the GUI only until a test genuinely needs otherwise.
- Input format, **`.loc` and `.gpx` both, decided this round (see the reference
  directory's current Q&A round): either is read, one file or several in one
  pick.** The earlier "`.loc` lists only, never the `.gpx` pocket query" is
  superseded by this round; the `.loc` facts measured then still stand, the GPX
  ones were read on the samples this round. Dispatch is on the file's **own root
  element**, never its name: `<loc version="1.0" src="Groundspeak">` goes to
  `loc.py`, `<gpx>` to `gpx.py`, anything else is refused with the root that
  was found - so a pocket query the user renamed still loads and a file that is
  not a cache list is refused even when its extension says it is. `lists.read_list`
  is that dispatcher: one `Cache` type, one `ListError`, one
  `no_caches` refusal, and it returns `(caches, other)` so the status line can
  name what the file left out.
  `.loc` shape, read on the samples: one `<waypoint>` per cache; the GC code is
  the `id` attribute of `<name>`, the cache name is that element's text (CDATA,
  and it ends with a newline that must be stripped); `<coord lat lon>` is decimal
  degrees, 6 digits in these files; `<type>`, `<link>`, `<difficulty>`,
  `<terrain>`, `<container>` are read and ignored.
  `.gpx` shape, read on the pocket query, its `-wpts.gpx` twin and three single-cache
  downloads (two from the site's JS export, `creator="Geocaching.js ..."`): default
  namespace `http://www.topografix.com/GPX/1/0`, Groundspeak block
  `http://www.groundspeak.com/cache/1/0`; one `<wpt lat lon>` per cache; the code is
  the `<wpt>`'s `<name>` **element** - no attribute as in `.loc` - and `<urlname>`
  holds the cache name, which matching never reads; `<name>`, `<placed_by>` and
  `<owner>` live **inside** the `<groundspeak:cache>` child of the `<wpt>`, one
  level below it, so a search of the waypoint alone finds neither (that is why
  an empty Comment was measured once); the decimals are 6 here where a `.loc`
  writes up to 15, which is another reason the coordinates carry no identity.
  The uploader half of the Description string comes from **`<groundspeak:owner>`,
  not `<groundspeak:placed_by>`**: measured against a pocket query and its `.loc`
  twin, 20 of 20 `.loc` uploader parts equal `owner` while `placed_by` carries an
  extra `", …"` for 4 of them, so `owner` is what makes one cache carry the same
  Comment whichever format it came from (18 of 20 byte-identical; the 2 exceptions
  are double spaces the site itself writes differently in the two exports, and
  nothing is normalised: the file's text is the file's text).
  Consequences decided with the addition: `available`/`archived` exist only in
  `.gpx` and are **read and ignored** exactly like the `.loc`'s
  `type`/`terrain` fields, so an archived cache loads and the user filters when
  the file is made; descriptions, hints, answers and log entries exist only in
  `.gpx` and are never read at all, so no third-party text reaches the device
  beyond the cache name and its uploader; the Description keeps the whole
  `<cache name> by <uploader>` string, cut at the field's 50 bytes and never
  mid-character; a `<wpt>`/`<waypoint>` that is not a geocache - the parking and
  reference pseudo-codes (`PKxxxxx`, `R0xxxxx`) and the answer point a mystery
  download carries (`AB1D5TR`) - is reported and never a row of the table, the
  `-wpts.gpx` companion (which holds only those: `R0B2TFM`, `PK2M4RW` in the
  sample) is refused by name in the status line, and a file with no geocache code
  at all is refused before any plan exists.
- Reader layout, decided with the `.gpx` addition: `lists.py` owns `Cache`,
  `ListError`, the root-element dispatch and the shared `no_caches` refusal;
  `loc.py` and `gpx.py` are the two readers, each returning `(caches, other)`,
  each importing `Cache`/`ListError`/`no_caches` from `lists.py` - and `read_list`
  imports the readers **lazily inside the call**, because a top-level import of
  them from `lists.py` would be a cycle. `GC_CODE` has one home, `fit.py`: the
  duplicate a draft put in `lists.py` is gone, and both readers test a waypoint
  with the regex the device's own Names are tested with. `sync.Table.add_list(path)`
  reads through `lists.read_list`, accumulates `self.other` (the non-cache
  waypoints: kept for the status line, never a row) and returns its counts as
  data - `(name, caches, new_rows, onto_rows, other)` - because the wording is
  `sync.load_line`'s, one file at a time, and the caller composes
  `N file(s) loaded: …` when one pick brought several. `__main__.py`'s
  `--cache-list` takes any number of files (`nargs="+"`), any mix of formats.
- On-device shape: one **saved location** per geocache. Not courses, not plain waypoints.
  All of them live in a single device file, verified on the unit as `GARMIN/Locations/Locations.fit`
  (folder name `Locations`, not `LOCATION`). It is present even with zero saved locations: 110
  bytes, holding only the file-identity and file-creator messages. Read and write that whole file; a
  pocket query delta is a rewrite. **Measured: the device merges what is
  sent instead of replacing the file, so rewriting without the stale entries
  does not drop them - removal is a delete of the file object over
  MTP first, then the push, and that route is measured (see the
  write-target bullet). The record
  layout inside it is read from the file's own definition message; the
  forum-derived one was wrong.
- Sync model: match by geocache code, never by display name **and never by
  coordinates**. Decided this round: the POI Name is the identity - "for our
  caches these are always uniquely identifiable" - so no coordinate tolerance is
  needed and none is implemented (the old **±1 semicircle** compare is gone). A
  code that is both on the unit and in the list is **rewritten from the list**:
  Name, latitude, longitude and Description come from the file, so a point that
  moved and a missing Comment both land. Measured consequence of that choice:
  against the unit's current 20 records such a rewrite changes **all 20** - the
  unit holds the cache name without the uploader where the list says
  `<cache name> by <uploader>` - and moves 7 of them by
  1..5 semicircles (<= 2 cm, the file's own 6-decimal rounding), so re-pushing a
  list is not "already in sync" unless the unit's file already carries the
  list's bytes; `sync.identical` compares record bytes ignoring order, and that
  is the only test behind the refusal. A device entry whose Name carries no GC
  code is foreign content: it gets **a row of its own with a box** (see the
  Table UI decision) - kept by default, deleted only when that box is
  unchecked, because decided, nothing important is saved on this unit and
  deleting one is the user's call. A row the unit holds that no loaded list
  names travels into the written file **byte for byte**, unknown fields and
  the icon index included.
- Name format, decided: **code-first**. A saved location's Name is the geocache code
  (`GC8W5EP`) and the cache name goes into the Description field. `Cache Name - GCxxxx`
  was rejected: the Name field is **32 bytes** on the wire (the forum's "15 bytes"
  was wrong, corrected by the measured record layout below), too short for a cache
  name and a code in general, and matching reads the code straight out of Name;
  truncation can only ever happen in Description, which the unit displays as
  **Comments** (measured: cache names with umlauts and all).
- Table UI, decided this round: the plan textbox is replaced by an **interactive
  table** - one row per geocache code, the unit's rows and the loaded lists' rows
  in the same place - with a **line of status** below the buttons holding the
  reports (a debug box kept a log there; it is gone, see the GUI bullet below).
  - Colours: a record that **stays** is blue (cyan since the dark theme this
    round added), a record **going in as new** is green, and a red row is
    **out of the file** - either an unchecked row the
    unit holds (a deletion) or an unchecked row only a list holds (withheld).
  - **A clicked row keeps its colour**, decided this round: the treeview's
    own selection state must never paint a row, because the hue is the row's
    meaning. The fix is the tree being built **`selectmode="none"`** in
    `gui.py`: measured on this Tk, that option leaves `selection()` empty after
    a click on a row (the default `extended` puts the clicked row in it), so
    no selected state can paint anything. The two routes tried first do **not**
    work and are gone: a `style.map("Treeview", ...)` for `selected` did not
    remove the tint (commit `88987f8`, whose status line the user rejected),
    and `App.on_click` calling `selection_clear()` runs **before** Tk's class
    binding `ttk::treeview::Press`, which does the selecting afterwards - see
    `/usr/lib/tk8.6/ttk/treeview.tcl`: `select.choose.none` only moves the
    focus. `theme.py` therefore carries **no** selected-state mapping, and says
    so in a comment, so the real fix cannot be hidden behind a dead one; the
    `EDGE` value that used to sit in that mapping is what read as a pale band
    across the line the user clicked.
  - **One box column works both ways:** unchecking a green row keeps it out of
    the written file, unchecking a blue row deletes it from the device. **Absence
    from a loaded list no longer deletes anything**, which is the point of the
    table: a short list can no longer quietly drop 20 saved locations.
  - The user may load **several list files in one session** - `.loc`, `.gpx`, any
    mix, in one multi-select pick or by pressing **Import List** again: they
    accumulate into the one table and the one desired state, and where two files
    carry the same code **the later load wins** - that file's point, Comment and
    name land in the row, and the row names the file its values came from. A
    refused file inside a multi-pick is named and does not stop the others; when
    none of them loaded, the reason is raised instead of reported as a success.
  - Apply says: **"This will delete x, keep y, and add z locations to your
    device"**, with unchecked loaded rows called out as withheld.
- GUI, decided the round after the table: five buttons, left to right - **Read
  from Edge**, **Import List**, **Apply**, **Restore backup**, **Clear** - and
  those names are used everywhere the old wording appeared: the file-dialog
  titles (`Import List (.gpx or .loc)`), the status line, `README.md` and `doc/`. The
  debug
  box is **removed**: reports - the device read, an imported list, the
  pseudo-codes, every refusal and error, the note after a send - go to the
  **status line only**, one line rewritten by the next action, so no report is
  multi-line and nothing needs scrolling. The delete-then-push route text is
  **not in the code** (no `APPLY_ROUTE`/`RESTORE_ROUTE` constants): that
  explanation lives in `doc/how-it-works.md`, and the window says nothing about
  it. `sync.Table.set_device` returns the record count the status line shows
  after a read; `sync.Table.describe` and `fit.LocationsFile.describe` are gone
  with the box. Every report is **short enough to fit that one line**: the note
  closing a write run reads `sent | deleted object 344 | old file kept as
  <backup name> | unplug the Edge to index the file`, and a refusal is one
  sentence (`apply refused: already in sync: ...`).
- Gate and label, decided this round: **Import List**, **Apply** and **Restore
  backup** are disabled until a **Read from Edge** has succeeded in this session
  - the window enforces the read-first rule the confirmation only implied. One
  label, right end of the button row at button height, carries the state:
  `Not connected - Read required`, `Connected`, and after a send `List sent,
  unplug Edge` with **every** button disabled, the read button with them,
  because re-reading the unit before its boot has indexed the sent file is
  the replug hazard measured above - **Clear is the exception** (see the Unplug
  reset bullet): it opens no session, so it stays clickable in that state.
  `App.set_connected`, `App.set_sent` and
  `App.set_connecting` are the only writers of the four texts (`LINK_OFF`,
  `LINK_ON`, `LINK_SENT`, `LINK_READING` = `Connecting..`, amber like the sent
  state): pressing **Read from Edge** puts `Connecting..` on the label
  **before the session opens**, with `root.update_idletasks()` first, because
  tkinter freezes for the length of an MTP session and the word would else
  arrive only when the read is over; a failed read takes the label back to
  `LINK_OFF` with the buttons, and a list file given on the command line still
  loads before any read: the gate is on the button, not on the table.
- Unplug reset, decided this round: while the label reads `List sent, unplug
  Edge`, the app waits for the Edge to leave the bus and then forgets everything
  it knew - `App.reset_session` replaces the `Controller` and its `Table`
  wholesale (rows, device name, inbox listing, prepared file, and any list imported
  in this session), re-renders the empty table, puts the label back to `LINK_OFF`
  with the three gated buttons grey and only **Read from Edge** live, exactly
  the state a restart leaves, so no later read can concat onto the sent table.
  Detection is `device.edge_on_bus`: the `LIBMTP_Detect_Raw_Devices` enumeration
  **on its own** - no `Open_Raw_Device`, no folder listing, which together are
  what the measured crash needed - polled every `UNPLUG_POLL_MS` (1 s), started
  only by `set_sent`, stopping itself on the first absence. **This poll is the
  only timer in this app** and the narrow exception to the no-timer rule above.
  Caveat read off libmtp's own detect path: this Edge's VID/PID is not in its
  table, so the enumeration reads the USB interface descriptors for the MTP
  string - the bus is looked at, not merely counted. A bus check that raises
  never resets on a guess: watching stops and the line reads
  `unplug not detected: ...`.
- Clear button, decided this round: the fifth button, right of **Restore
  backup**, runs the same `App.reset_session` the unplug poll ends in -
  **no confirmation dialog**, because nothing on the device is touched and the
  wipe is of the window's own memory. It is kept out of `App.buttons` on
  purpose, so `set_sent` never greys it and it is not in `gated` either:
  clickable from the first render, through the read-gated states, through
  `List sent, unplug Edge`. Pressing it in the sent state also **cancels the
  poll** - `reset_session` clears `self.sent` first, which is what `check_bus`
  tests before re-arming - so the manual route and the detected one cannot
  stack. The status line reads `cleared: table empty, read from the Edge again`
  for the button and `device unplugged: table cleared, ...` for the poll, the
  one difference between the two routes.
- Window size, decided this round: it opens at **one and a half times** its
  content **width** and **two times** its content height (`1.5 * winfo_reqwidth`,
  `2 * winfo_reqheight`), measured after the first render and clamped to the
  screen. Not a fixed pixel size: the table's width is what `fit_columns`
  measured, so the slack has to scale with it. Both multipliers were cut from
  3 at the user's request - the width to 1.5 because the 663x287-asked run had
  opened 1989x861 on a 3440-wide screen, too much to cross with the eye, and the
  height to 2 a later round for the same reason in the other direction: three
  times the handful of rows this window usually holds is mostly empty
  `-fieldbackground`. Where the window lands is
  **left to the window manager**: `geometry` carries no `+x+y`, and that is what
  put it bottom right on this desktop. Adding a centred offset is a one-line
  change to that call if it ever bothers the user enough.
- Table width, decided this round: the columns **always span the window** - `fit_columns`
  still measures every column against its widest cell, then hands the tree's
  leftover width out in proportion to those natural widths and never takes
  any of it back below them, and `gui.py` binds the tree's `<Configure>` so a
  resize re-measures them. The tree is packed `fill="both", expand=True`, so
  the sum of the widths is what decides where the heading band stops: filling
  means it ends at the window edge instead of leaving `-fieldbackground` in a
  band to the right of it. The distribution is exact - the remainder of the
  integer division goes to the widest column - checked in isolation, not on
  the desktop.
- Dark theme, decided this round: the window is **always dark** - no light
  fallback and no system probe - in **Dracula's palette** (`#282a36` background,
  `#44475a` panels and selection, `#f8f8f2` text; rows: stay `#8be9fd`, new
  `#50fa7b`, out `#ff5555`), drawn by `edge_caching/theme.py` as its own
  `theme_create(parent="clam")` plus `tk_setPalette` for the classic widgets
  the file dialogs and menus are made of. **ttk everywhere**: the four buttons
  and both labels left `tk.*` for this, so one theme covers the whole window
  and the gated buttons grey out through the theme. Nothing is vendored: the
  ready-made packs (the MIT `TKinterModernThemes` sun-valley the idea came
  from, `ttkthemes`) bake their greys into ~74 per-state PNGs for six kinds
  of widget, so this repository's no-extra-dependency rule wins and no attribution
  line is owed. Measured on this Tk (**8.6**): its themes are
  `clam/alt/default/classic`, all light; `wm attributes(appearance=...)`
  exists only from Tk 9.0 and does nothing on X11; the ttk names
  `Treeheading` and `Treecell` **draw nothing here** - the heading band is
  the style class `Heading`, `Treeview -background` paints the rows and
  `-fieldbackground` the empty space below them, which is where the
  table's colours have to be set.
- File pickers and confirmations, decided this round: **not drawn by tkinter** -
  its dialogs keep the tk look and stay light where the window is dark - so
  `edge_caching/picker.py` spawns **the desktop's own dialog tool**, in the
  script convention's chain: `kdialog` (KDE) then `zenity` (GNOME) then tk's
  own dialog as last resort, for **all three** pickers - the two file picks and
  the save dialog the `.gpx` export opens - and all three yes/no
  confirmations. Measured again this host, and the earlier reading is out of
  date: **both** tools are installed - `/usr/bin/kdialog` (kdialog **26.12.0**)
  and `zenity` 4.2.2 (Arch package `zenity`), so on this KDE desktop kdialog
  is the tool the chain hands the dialog to. Arch's `extra.db` has that
  package named `kdialog` (also Debian/Ubuntu, Fedora, openSUSE under that
  same name). kdialog's `--getopenfilename [startDir] [filter]` prints the
  chosen path (exit 0 pick, 1 cancel) and `--yesno` gives 0 yes / 1 no /
  2 cancel, read off its own `--help` this round. `zenity --file-selection
  --file-filter="NAME | *.pat"` prints the
  path too, exit 0/1 and **5 = timeout** per its own man page; it has **no
  start-directory option**, only `--filename`, so under zenity the backup store
  is not pre-opened. `yad` (XFCE) is not installed and not coded for. **Dolphin
  is not the picker**: its CLI offers only `--select --split --new-window --admin
  --daemon` plus URL arguments - it can show a folder, never hand back what was
  chosen. There is no cross-desktop "system file picker" to call: `xdg-open`
  and `gio open` go the other way (open something *in* a desktop app, print
  nothing), and .NET's `OpenFileDialog` is Windows-only. A rewrite onto
  PySide6 (`QFileDialog` follows KDE theming for free) was considered and
  **rejected** this round: dependency plus rebuilding the table as a
  `QTableWidget`. **One dialog, several files, decided with the `.gpx` addition:**
  the filter carries both patterns (`cache list | *.gpx *.loc` for zenity,
  `cache list(*.gpx *.loc)` for kdialog) and the pick is multi-select -
  `picker.open_files` builds `kdialog --multiple --separate-output --getopenfilename`
  (flags listed in kdialog's own `--help` here - `--multiple`, `--separate-output`
  and `--getopenfilename` are all there, so the argv parses on this host; the
  dialog itself is still unaudited by eye, so treat a multi-select report from
  it as worth checking) then `zenity --multiple --separator=\n --file-selection`
  (zenity 4.2.2 is installed; the argv is measured by printing it, the dialog by
  the user) then `tkinter.filedialog.askopenfilenames`, which already returns a
  tuple. One **Import List** press takes a pocket query, a short `.loc` list and
  one single-cache download at once, and pressing the button again still
  accumulates. **Cancel is never an error**: a non-zero exit reads as
  "nothing picked" / "no", the run stops, and the status line says so. Nothing
  new is a hard dependency, and installing `kdialog` is the user's call, never
  done for them - it arrived on this host by the user's own hand, which is
  what turned the unmeasured kdialog routes live.
- Picker pre-flight, decided this round: a desktop tool that does not know the
  option it was handed exits **immediately** - non-zero, its complaint on
  stderr, nothing drawn - and since the pickers read any non-zero exit as a
  cancel, the user is refused a dialog they were never offered. `kdialog`
  26.12.0 with `--getdir` is such a pair (measured: `kdialog: Unknown
  option 'getdir'.`, exit 1). So `picker.py` asks the tool before using it:
  `_help_text(tool, group)` runs `kdialog --help` or `zenity --help-<group>`
  once per process (`lru_cache`), `_supports` looks the option up in that
  text, and `_pick_tool` walks the chain - kdialog, zenity, tkinter - on the
  option the route needs: `getsavefilename` for the save dialog,
  `getopenfilename` for the file picks, `yesno` for the confirmations. The
  `group` argument exists because zenity's file-selection options are printed
  by `--help-file-selection` - its top-level `--help` omits `--directory`,
  measured - so a check against the wrong help would wrongly skip a working
  tool. A tool that cannot draw this dialog is passed over rather than
  trusted.
- GPX export, decided this round: a saved location may be written **out** as a
  single-cache `.gpx` of its own - `edge_caching.gpx.write_cache`, the same
  module that reads that format, so the two halves share the namespace names,
  the code-is-`<wpt>`-`<name>` rule, and the `<cache name> by <uploader>`
  join. **One row per run, chosen by right-click over the row** (`App.on_right_click`
  + `App.row_menu`): the user asked for individual files, so there is no
  **Export** button and no "save the table" - a folder of files made by one
  click nobody looked at is the accident the Keep box exists for, and a menu
  item cannot be pressed by accident. **A save dialog is asked every time**
  (`picker.save_as`: kdialog `--getsavefilename [startDir] [filter]`, measured
  here - its own `--help` lists those arguments, and the first one may be a
  **file** path, which is what puts this app's name in KDE's name box; it
  was measured to draw a dialog - under a 2 s `timeout` it waits, exit 124.
  zenity's route is `--file-selection --save --filename=<path>` ("Activate
  save mode" + "Set the filename", read off `--help-file-selection`, exit
  0/1/5 as the file pickers; that same help marks `--confirm-overwrite`
  "DEPRECATED; does nothing", so no prompt of the tool's is relied on;
  tkinter's `asksaveasfilename` last), because a fixed store needs explaining
  and a dialog does not. **The folder chooser this export used to open is
  gone by decision**: the user asked for a "Save as" dialog with the name
  pre-filled, so naming the file belongs with choosing where it goes, and
  `--getexistingdirectory` - the option the fix before this round settled
  on - has no caller left. **The name typed in is
  `<code> - <cache name>.gpx`**, the same string `gpx.file_name` has always
  built: code first because it is the identity, so two files cannot collide
  and re-saving refreshes one file; `/`, control characters and the
  shell-hostile `<>"|?*` become `-`, head/tail spaces and dots are cut, the
  cache name is capped at 80 characters **for the name only**, umlauts and
  spaces survive (the device displays umlauts in Comments already). A typed
  name holding no `.` gets `.gpx` added by `gpx._with_extension`, the one
  home of that rule, and an extension the user typed stays as typed. The
  dialog **starts in the folder the last file of this run went to**
  (`Controller.last_export_dir`, set only after a write succeeds, so a
  cancelled or failed save leaves it alone): one run only, since that
  attribute lives on the object `App.reset_session` replaces, which is why
  **Clear** and the unplug reset forget it with the table, and a remembered
  folder that is no longer a directory falls back to home. **An existing
  file is replaced** and the status line says `replaced a file that was
  already there` - the point is to refresh a file the user keeps. The record
  written comes from **`row.device`**, never the list's values: the export
  archives what the unit holds, and a row only a list names has its menu
  item **greyed** (`entryconfig(0, state="disabled")`) instead of opening a
  save dialog for nothing. **No MTP session is opened**, so the export works
  from any state holding rows, `List sent, unplug Edge` included, and never
  disturbs a prepared file. Only the three facts the device carries go in
  the file - point, code, and the Comment split at the **last** ` by ` into
  `<groundspeak:name>`/`<groundspeak:owner>` (with `<placed_by>` written too,
  which is what other tools read) - never a type, difficulty, terrain,
  container, description, hint or log entry, because this app never reads
  those and would be inventing them. Measured locally: every record of every
  `Locations.fit` kept on this host (396 records, 24 device dumps plus the
  backup store) round-trips through `lists.read_list` to the same code, the
  same Comment text and the same point to 6 decimals (worst 4.1e-7 deg, the
  site's own rounding); two caveats fall out and are written in
  `doc/how-it-works.md`: a Description with head/tail spaces comes back **stripped**
  (6 such records here), because every GPX reader trims element text, and a
  device row whose Name is not a GC code exports fine but re-imports as a
  point this app refuses to make a row from, since it never guesses a code.
- Right-click route, measured over two rounds after the export was reported
  broken ("there's no right lick menu", then "shows now, but disappears on
  right mouse button release. Unclickable"). Two Tk facts, both measured on
  this host (8.6): **`tk_popup` is a method of `Menu` and of no widget** - the
  shipped `self.tree.tk_popup(...)` raised `AttributeError`, which Tk prints
  only to a terminal, so no menu appeared at all; and a menu posted **outside**
  Tk's popup route is unposted by the first button release that lands on it
  (`/usr/lib/tk8.6/menu.tcl`: `bind Menu <ButtonRelease> {tk::MenuInvoke %W 1}`,
  whose last branch unposts whenever `Priv(popup)` is empty), so posting on
  the *press* left a menu that lived only while the button was held. The route
  now is: `<ButtonRelease-3>` on the tree → `App.on_right_release`, which
  posts `row_menu.post(event.x_root, event.y_root)` and **leaves it up** - the
  point Windows and KDE show a context menu at - and the pick is the next
  left/middle click **on the menu** (`App.on_menu_release`, bound on the menu
  widget), a route Tk's own `invoke active` may also take once the pointer
  has moved over the menu (its `<Enter>`/`<Motion>` bindings set `Priv(window)`
  and activate the entry); both end in `App.save_gpx`, which clears
  `self.picked` the moment it acts, so a row cannot be saved twice. A left
  click anywhere else while the menu is up is refused by `App.on_click` -
  it closes the menu and changes no Keep box - and `<Escape>` runs
  `App.close_menu`. `post` takes **screen** points: window at +300+200,
  `post(50,50)` puts the menu at screen 50,50, and `winfo_containing(50,50)`
  reads `.!menu` while (350,250) reads the treeview. `Controller.gpx_missing`
  is asked **before** the save dialog, so the greyed item's refusal cannot
  cost a dialog on the user's desktop.
- The user runs the **installed** copy, not the checkout: `~/.local/bin/edge-caching`
  loads `edge_caching` from `~/.local/lib/python3.14/site-packages/`, which is
  a plain copy - measured this round, when the shipped menu bug was still
  there while the repository was already fixed. So a fix reaches the user only
  after they pull **and** re-run the decided install command
  (`doc/development.md`); a repository edit alone changes nothing they can see,
  and a headless test of the checkout proves nothing about what their desktop ran.
- Every device mutation is gated: show the table and its counts, then apply only
  after confirmation.
- The Edge 1050 exposes no mountable filesystem: every file operation goes through the
  device's transfer protocol (MTP, the same one Windows Explorer uses when the unit is
  plugged in), which Python does not implement. So some external thing carries the bytes,
  and that choice is a real decision, not an abstraction: on Linux either the libmtp
  that is already installed on the development host (reached through `ctypes`, or driven
  through its `mtp-*` command-line tools) or the KDE desktop's own MTP service. Never
  through `lsblk`/`udisksctl`. The KDE service can hold the device, so expect to have to
  take it over before a session works - and never do that silently. jmtpfs is ruled out:
  it is not available as a package on the development host, and installs from third-party
  repositories are discouraged there. Windows support is deferred for this round, but the
  device layer must not hard-wire Linux-only assumptions beyond the transport itself.
- FIT licensing, hard rule: `garmin-fit-sdk` is under Garmin's FIT Protocol License,
  whose terms forbid distributing it or any derivative under GPL. Never vendor, copy, or
  translate its source or message definitions into this repository. Implementing the FIT
  protocol in our own code is permitted; a user-installed SDK used as a local diagnostic
  is permitted. Decided: the app implements its own minimal FIT reader (file header,
  the record types saved locations need, write-back) and carries no runtime dependency
  on Garmin's SDK and no code derived from it.
- Transport, decided by the device: libmtp 1.1.23 already installed on the development
  host. It lists the unit (Manufacturer Garmin, Model Edge 1050, firmware 3322) even though
  its VID/PID is not in libmtp's table - the MTP interface string is what makes it work -
  and `mtp-detect`, `mtp-filetree` and `mtp-getfile <fileid> <path>` all ran clean with the
  desktop file manager open and no KDE MTP service installed. Drive those tools, or the
  library through `ctypes`; never through `lsblk`/`udisksctl`.
- Dependency names, read off the packages themselves: `_load_libmtp` tries
  `libmtp.so` then `libmtp.so.9` before the absolute paths, because the
  unversioned link is the **dev-package** name everywhere except Arch. Arch's
  single `libmtp` package holds `libmtp.so`, the header, the `mtp-*` tools and
  `69-libmtp.rules`; Debian's `libmtp9t64` holds only `libmtp.so.9` +
  `libmtp.so.9.4.0` and pulls `libmtp-common` (the udev rules and hwdb), with
  `libmtp-dev` adding `libmtp.so` and `libmtp.h`; Fedora's `libmtp` holds the
  versioned soname plus the udev rules, `libmtp-devel` the link and header. So
  the runtime package is sufficient and the app needs no header and no compiler.
  `tkinter` ships inside Arch's `python`, and is `python3-tk` on Debian/Ubuntu
  and openSUSE, `python3-tkinter` on Fedora/RHEL. Nothing about either comes
  from `pip`, and the README Requirements section carries those commands.
- `mtp-sendfile` is broken on this unit. libmtp tries to resolve the target storage
  (`get_suggested_storage_id`) by enumerating the metadata of every object, and this Edge
  rejects that call (error 02fe: `get_all_metadata_fast(): could not get proplist of all
  objects`), so `mtp-sendfile <local> <remote>` fails with 2009 even though folder creation
  via `mtp-newfolder` succeeds. The ctypes route using explicit parent/storage handles is
  the one that works: `LIBMTP_Send_File_From_File(dev, local_path, LIBMTP_file_t*, ...)`,
  filling the struct's `parent_id`, `storage_id`, `filename` and `filetype` yourself.
  Folder ids used: `GARMIN` 1, storage `Internal Storage` 0x00010001.
- Write target: `GARMIN/Locations` (folder 23) refuses uploads with
  `PTP Layer error 200f: ACCESS DENIED`. The inbox `GARMIN/NewFiles` (folder 43)
  accepts them; a `.fit` sent there with the device's own name is stored, read back
  byte-identical, and the device absorbs it on the next boot (unplug required) and
  leaves the inbox empty again. Measured: that file **merges** into
  `GARMIN/Locations/Locations.fit` - an 8-record file whose codes were disjoint
  from the 20 on the unit was followed by **28** saved locations, and the
  downloaded file held 28 records (3540 bytes) - so the inbox file is *not*
  a replacement and cannot delete anything by omission. The earlier 3-record
  probe could not tell the two apart: its records were a subset of what was
  already on the unit, so 3 was the expected answer either way.
  The removal test is staged in the inbox (the device's own 8 Ahrtalbahn
  records, byte-identical copies, as the whole file): **8 saved locations
  after the next unplug = omission deletes after all; 28 = merges keyed by
  code, so stale entries survive and the sync model needs a real removal
  route; 36 = blind append, no dedupe by code, so repeated pushes duplicate.**
- **Answer, measured: 28.** The inbox file was absorbed and the unit still
  showed 28 saved locations, so **omission does not delete**. The inbox
  demonstrably *adds* (round 5's disjoint 8 went from 20 to 28) and nothing
  else. Deletion, and re-pointing, need a different route; the whole-file
  rewrite the app renders is only half a sync; the other half is
  the delete measured below.
- **Replace loop verified through the GUI by the user:** read the device, load
  the list, Apply (delete the object, then push the file to the inbox), unplug
  - and the saved-locations screen showed **exactly the new list**, nothing
  stale. That confirms the delete-then-push route end to end, which is why
  `Apply` keeps running it **even when the table removes nothing**: a merge
  would silently keep the records the unit already holds.
- The removal route, measured end to end: **delete the `Locations.fit` object
  in `GARMIN/Locations` over MTP, then send the rewritten file to the inbox.**
  Folder 23 refuses object *creation* (`200f`) and allows *deletion*; after
  `LIBMTP_Delete_Object` the folder re-listed empty in the same session. The
  boot that followed came back with **20 saved locations** and the file read
  back from the unit held exactly the 20 records pushed (2572 bytes, field
  `254` renumbered 0..19 in its own order), so **delete + inbox push is the
  route: add, update and delete all work by rewriting.** That is what
  `Device.delete_file` does, and it **verifies the folder no longer holds the
  name before anything is pushed**: a silent failure would merge the new file
  into the records that were meant to die, so `Controller.apply` aborts. The
  device's own file is downloaded and parsed before the delete
  (`_gitignored/device-run/Locations-before-delete.fit`), so a boot that comes
  back wrong goes straight back in a new session.
- The device's saved-locations file is **not byte-identical to what was sent**:
  the unit re-orders the records (the 20 came back starting `GCBKZPF`, not
  `GC8W5EP`) and renumbers field `254` to match its own order, so a pushed
  file and the file read back differ in sha while holding the same records.
  Compare by code set, never by bytes; ids are re-used too (the file was object
  344 again after the boot).
- What the merge does with a code it already has, read off the bytes of the
  unit's own file: it **keeps its own record**. `GC52X8J` was on the unit before
  this app pushed a copy, and the file still holds the unit's latitude (field
  `1`, one semicircle off this pocket query's) while every other pushed record
  matches what was sent. Measured once, so treat it as a lead: the confirming
  probe is a file that repeats an existing code ~0.01 degrees off and asks whether
  the map point moves. Until it moves, the inbox demonstrably **adds only** -
  re-pointing a cache or giving one a Description is not possible by push.

- Opening the device must be **uncached**: `LIBMTP_Detect_Raw_Devices` then
  `LIBMTP_Open_Raw_Device_Uncached`. The cached route is the KDE desktop's device
  object and refuses `LIBMTP_Get_Files_And_Folders`, so nothing in this app opens
  it that way.
- The folder tree is walked with the same call the files are listed with:
  `LIBMTP_Get_Files_And_Folders(dev, storage_id, folder_id)` with **folder id 0**
  returns the whole index (measured: 1247 entries, folders included). `LIBMTP_Get_Folder_List`
  returns NULL on an uncached device, the header's own root sentinel
  `LIBMTP_FILES_AND_FOLDERS_ROOT` (0xffffffff) returned only the 2 storage roots,
  and `LIBMTP_Get_Filelisting` is deprecated and returned 0 items. Ids shift between
  sessions and ids of deleted objects get reused, so nothing is remembered across runs.
- Storage ids come from `LIBMTP_Get_Storage` plus a raw byte read of
  `LIBMTP_mtpdevice_struct::storage` (offset 24) and `LIBMTP_devicestorage_struct`
  (72 bytes: id @0, `StorageDescription` @40, `VolumeIdentifier` @48, `next` @56)
  through `ctypes.string_at`. Mirroring those two structs with `ctypes.Structure`
  and dereferencing them **segfaulted the process on this host** - the file struct and
  the raw-device struct mirror fine, so the fix is specific to these two.
- In `LIBMTP_file_struct`, the `next` field must be typed `POINTER(_FileStruct)`:
  a `c_void_p` there returns an int and the linked-list walk dies at
  `'int' object has no attribute 'contents'`.
- **Device hazard, measured: connecting and listing the unit seconds after a replug
  crashed the Edge.** A watcher that waited for the device to reappear and then read
  it immediately took the unit down and had to be killed by hand. No auto-connect,
  no reconnect loop, no timer-driven re-read anywhere in this app: one explicit
  session per user action, each closing its own device. The one timer that does
  exist is the unplug poll (see the Unplug reset bullet above): it enumerates the
  bus and never opens or lists the unit, so it is not this route.
- The app checks its own work twice: a device file whose length, `header_crc` or
  trailer does not add up is refused before a plan is built, and
  `sync.Table.build` renders, re-parses and re-checks the candidate file (record
  count and CRC self-check) before anything is offered for upload. No coordinate is
  compared when planning - identity is the Name - and the one coordinate fact
  worth remembering is that the file's 6 decimal degrees are already 3 semicircles
  of rounding (measured up to 5 against the unit's own records, ~2 cm), which is
  why a coordinate could never have carried the identity.
- libmtp reads the C library's locale, so the app fixes it for **its own process**
  before libmtp initialises. Nothing in the user's locale configuration is touched.
- libmtp 1.1.23 has no FIT filetype: its `LIBMTP_filetype_t` enum ends at
  `LIBMTP_FILETYPE_UNKNOWN = 44`, which is what `find_filetype` assigns to `.fit`.
  The Edge accepted the upload with that value, so filetype 44 works for sending;
  whether the device's boot-time parser cares about the MTP type tag is untested.
- FIT CRC scheme, measured on all three device samples: CRC-16, reflected, polynomial
  `0xA001`, init 0, no final xor. `header_crc` covers header bytes 0..12; the 2-byte
  file trailer is the CRC of the whole data block written little-endian; the CRC of
  the entire file including both CRCs is `0x0000`, which is the self-check to run
  before every write. This is what makes the no-SDK writer possible.
- KDE conflict, decided: detect and instruct, never work around it silently, and **never
  close the user's file manager**. On the development host nothing was holding the device and
  nothing needed to be closed.
- Capacity, decided and closed: the app refuses above **100** saved locations and
  says so - counted over the **checked** rows of the table, and the refusal stays
  at Apply: the table does not colour the overflow rows, it lets you look at
  them and stops the button. 100 is the **cap in force**, not a measured device
  limit and not a safety net for a later measurement: the user is content with
  100 saved locations on this Edge and does not want the real ceiling probed. Do
  not raise the number without a measurement, and never describe 100 as the
  device's limit.
- Traditional caches first, decided: the cache list's type is read
  (`<type>Geocache</type>`) and **not used**, so a multi or mystery cache is pushed
  at its declared point under the plain geocache code. That is a listed TODO in
  `README.md`, not something to code around now; the sub-location naming rule
  (`-1`/`-2`, `-S` for a solved mystery point) stays deferred.
- Backups, decided: the `Locations.fit` downloaded before each apply is kept as a
  **named session artifact** under `~/.local/share/edge-caching` (`XDG_DATA_HOME`
  wins), named `2026-12-06-1510-before-20caches.fit` so the list sorts by time,
  and the app keeps **at most 10** of them, dropping the oldest; only names this
  app wrote are ever deleted. A **Restore backup** action sends a stored file
  back over the same delete-then-push route - verbatim, no diff, because the
  inbox file only merges - after backing up what is on the unit now. These
  artifacts are the rollback: the device's own copy is not needed.
- No post-boot verification, decided: the file is checked before it is sent (rendered,
  re-parsed, CRC self-check, record count) and the delete is verified in the
  same session; after the push the run ends and the user unplugs and finishes.
  Reading the unit back and diffing it against the plan is deliberately not part
  of the flow.
- Empty run, decided: under the table the **only** refusal is a file that would
  come out **byte-identical** to the one the unit holds (`sync.identical`, record
  bytes, order ignored) - "already in sync" - and such a run **opens no MTP
  session**: it would still delete the unit's file and cost a boot for no effect.
  A run that rewrites values is allowed, because those bytes differ.
  `Controller.prepare` stops it; `apply` keeps its own "nothing prepared" gate
  ahead of that check.
- The tkinter freeze during a session is accepted: one MTP session per button
  press, synchronous, no threads and no watcher - see the device hazard above.
- The KDE-holds-the-device branch stays untested on this host: nothing there has
  ever held the unit. The code path exists, detects and instructs; do not build
  test scaffolding for it.
- Parking and reference points, and the `-wpts.gpx` companion: **out of the app
  as a rule, with `.gpx` now read this is a live route, not a dead one** - the
  pseudo-codes are the same in both formats, and a mystery download carries its
  answer point (`AB…`) as a second `<wpt>`. A `<waypoint>`/`<wpt>` whose code is
  not a geocache code is reported and never pushed, and a file with no GC code
  at all is refused before a plan exists, the refusal naming the pseudo-codes it
  saw, which is what makes a `-wpts.gpx` picked by mistake explain itself on the
  status line. Multi-cache and mystery-cache handling stays later work with its
  own naming rule (`-1`/`-2` per location, `-S` for a solved mystery location);
  do not code for it now.
- Build order: a **read-only device run comes first** - plug the Edge in, list
  `GARMIN/Locations/`, dump the device's own saved-locations file, and record what it
  actually contains. Only then write the app, against those measurements. Done: the
  forum-derived layout was replaced by the measured one below; the 15-byte Name limit
  from the forums was wrong, the Name field on the wire is 32 bytes zero-padded.
- Record layout, read from the file's own **definition message** (the data block
  opens with one definition per message type, listing every field as id, size, type),
  verified on the device's `Locations.fit`: saved locations are **message 29**, a
  record of `0x02` plus **120 field bytes**, little-endian, in this order (offsets
  counted from the record start, the `0x02` included):
  field `253` u32 @1 = `1165490472` | field `0` 32-byte string @5 = **Name** (the
  GC code, ASCII zero-padded) | field `1` s32 @37 = latitude | field `2` s32 @41 =
  longitude, both in semicircles `round(deg * 2**31 / 180)` | field `18` sixteen u8
  @45 (all `0xFF`, unset) | field `254` u16 @61 = **the record's index in the
  file** (measured: 0,1,2…27 in file order in the unit's own 28-record file - it
  renumbers what it absorbs) | **field `3` u16 @63 = 81
  (bytes `51 00`), the icon index** | field `4` u16 @65 = `0xFFFF`
  (unset: the altitude slot) | field `5` u16 @67 = `0xFFFF` (meaning unknown) |
  **field `6` 50-byte string @69 = Description** (empty in the unit's own records)
  | field `17` u8 @119 = `0xFF` | field `21` u8 @120 = 1.
  The empty 110-byte `Locations.fit` declares no message 29 at all. The app re-reads
  that definition (`fit._layout_from`) and refuses a file whose message 29 puts the
  fields elsewhere, instead of reading records through a layout it has not seen.
  **Writing** needs no template and no read-back first, decided this round: the
  app authors a record and its 42-byte definition message from `fit.RECORD_FIELDS`
  and `fit.RECORD_DEFAULTS`, and those bytes are not guesswork - that definition
  is byte-identical in every file read from this unit, and re-authoring each
  record of every local sample from its parsed values came out byte-identical
  (50 records over 24 files). A file with records carries a message-29
  definition: the unit's own when it had one, the emitted one when it had none
  (the empty unit file has none, so a unit with nothing saved can still be
  given its first caches). A file with no records carries no definition, which
  is the shape of the unit's own 110-byte empty file. The file's
  `FILE` and `FILE_CREATOR` messages carry the unit's identity (product 4440,
  `garmin_product` `edge_1050`, `type` 8, `manufacturer` `garmin`,
  `software_version` 3322 = the firmware) and the header's `profile_version` tracks
  the authoring software: emit a file whose header and identity messages are copied
  from the device's own file, never invented.
- Icon, measured and rejected: field `3` (u16 @63) **is** the icon index - a
  probe pushed 0, 1, 2, 4, 8, 16, 32 and 80 there and the map screen drew
  different symbols for those records, while the 81 the unit writes for itself
  is the cache box. Decided: the app **never re-points field `3` of a record it
  took from the unit** - the other values are symbols the map reserves for its
  own purposes (an elephant, an airport), so re-using them for caches would
  falsify the map, and the field travels unchanged with the record it was copied
  from. A record this app **creates** has to carry something there, and it
  carries the unit's own 81. After the probe, a cleanup file set every record
  back to 81 and went through delete + inbox push. Custom POI icon kits (POI
  Loader `.ovk`/`.ovl` BMP sets) are a different subsystem from saved locations
  and do not apply to this file.
- Field `254` is never rewritten either: a record copied from the device keeps
  its own bytes there, so a file this app writes can repeat an index or leave a
  gap in it. Measured: the app's own files pushed to this unit carried duplicated
  indices (`0,1,0,0…`) and were absorbed without complaint, and the unit renumbers
  the field to its own order when it indexes the file, so nothing downstream
  reads it. Records the app **creates** carry their position there.
- Parsing rule, decided with the "no read-back needed" round: `fit.py` walks the
  data block **message by message** - a definition message (header byte bit
  `0x40`) states its message id and each field's `(id, size, type)`, and a data
  message's length is the sum of its definition's field sizes. Every message that
  is not a saved location travels back out byte for byte in the file's own
  order, and a data message with no definition to size it ends the walk: the
  rest is kept verbatim and the reason is put in `LocationsFile.notes` for the
  status line. The old scan for the record's five-byte frame is gone - it
  stopped at the first record whose frame did not match and left everything
  after it unread, which is the leading suspect for the "saved locations on the
  unit are missing from the table" report.
- Table identity, measured consequence to keep visible: the table has **one
  row per Name**, so a device file holding one code twice shows fewer rows than
  it has records. Nothing was measured that produces such a file, so nothing is
  repaired; what `read_device` must do instead is say so - the file's byte size,
  its record count, any unread message range from `notes`, any Name the file
  holds more than once, and `N records became M row(s)` when the two differ. A
  read whose line says that is a saved location the user can now see is not
  reaching the table, instead of one that vanished silently.
- Publish failure diagnostics, decided this round while the report is open: a
  failed send names the byte size it offered and the local file's path
  (`sending Locations.fit (2572 bytes, /tmp/…) to folder 43`), and the line
  `LIBMTP` returns is already appended verbatim. A push that fails **after** the
  delete names the backup to send back - the unit's file is gone by then, so
  the recovery is spelled out on the status line. After a failed send the inbox
  is re-listed **in the same session** and what it holds is appended: a half
  object is the only sign this window has that a push did not land. A send that
  did succeed now also checks that the inbox holds `Locations.fit` at the byte
  size that was sent, and says so when it does not. `EDGE_CACHING_MTP_DEBUG=1`
  in the environment turns on libmtp's own PTP/USB trace (`LIBMTP_Set_Debug(0xFF)`
  before `LIBMTP_Init`) on the process's stderr, so a run started from a terminal
  shows the library's side of a refusal. None of this is a second status line:
  everything shares the one line, and none of it re-reads the unit.
- Description is field `6`, 50 bytes, zero-padded, UTF-8, and measured on the
  screen: it is what the saved location shows as **Comments**, cache names with
  umlauts and all. Decided: **every** record the app writes carries the list's
  whole `<cache name> by <uploader>` string there, because a code present in
  both is rewritten from the list (see the Sync model decision). Measured: the
  20 records the unit holds now show the name **without** the uploader, so the
  next apply of that list changes all 20 Comments. Truncation can only happen
  in this field, never mid-character, and matching never reads it.

- Record provenance: the two probe records came from **Garmin Express**, whose bytes
  are Garmin's own and known to be accepted, so the layout measured there is the
  layout we emit. Caveat, sharpened by the measurement: that file's `FILE_CREATOR`
  reports `software_version` 3322, the firmware version, not Express - so the measured
  layout may already be the Edge's own writer, which is the better case. Copy records
  byte-for-byte from the device's file and change only Name, latitude, longitude and
  the Description (field `6`); the icon index and every other field travel unchanged
  unless a probe explicitly asks for them. If a push leaves a `.fit` on disk, that
  file is the primary artifact: it is readable without touching the device.
- No test suite this round, decided: nothing is automated against the app; the
  loop is verified by hand in the GUI until the user is happy with it, and the
  suite that comes later orchestrates the GUI and the device in one loop. The
  old suites are gone from this repository's history - see the squash note under
  Git. Nothing that is committed may reveal the near-home pocket query, and no
  `.fit` device dump is ever tracked: they live under `_gitignored/device-run/`
  and are read only by hand. **`tests/` is deleted with the suite, decided this
  round** - its only content was the `Ahrtalbahn.loc` fixture, and the sample
  a run needs is copied in by hand instead - so `.gitignore` no longer carries
  the `!tests/fixtures/*.loc` exception.
- Files written to the device are only indexed when the device is unplugged. Plan the write
  loop around that.
- Repo hygiene: no hardware leftovers. No KiCad/FreeCAD/PlatformIO rules, no PCB or 3D-print
  directories, no kit or storefront badges. `_gitignored/` scratch directories are created
  locally as needed and ignored. Nothing personally identifiable about this user's
  environment is ever tracked, in a file or in a commit message: no near-home cache
  names, no near-home pocket-query filename, no device dump, no machine path. **No
  cache list is tracked at all** - the `Ahrtalbahn.loc` fixture went with the
  removed suite (see the No test suite bullet) - so a public sample list is
  something to add and decide, never something to assume exists.
- Licensing: GNU GPLv3 only (`LICENSE`). No Creative Commons license, no storefront references
  in this repo.
- Docs layout, decided this round: `README.md` is written for a reader who does
  not code - what to install (**one command, no caveats**: Arch's
  externally-managed Python, the `--break-system-packages` flag and the
  start-menu file locations belong in `doc/development.md`, not here), the four
  buttons, what Apply does, where to look next. The professional detail lives in `doc/how-it-works.md` (input format,
  table rules, refusals), `doc/fit-format.md` (the saved-locations file and the
  writing rules), `doc/device-mtp-notes.md` (what was measured on the unit over
  MTP) and `doc/development.md` (environment, a device run, deferred work). The
  README carries no "Known limits" section, no TODO list and no promise of
  unimplemented behaviour: deferred work is recorded in `doc/development.md` and
  here. Neither the README nor `doc/` mentions the reference directory or
  `EDGE_CACHING_REFERENCE` - that stays an agent note in this file only.
- Diagrams, decided: `doc/design-diagram.svg` and `doc/sync-flow.svg`, authored
  in draw.io and committed as **SVG only** - the export embeds the diagram in
  the SVG's `content` attribute, so the file re-opens in draw.io and no sidecar
  source is kept. The README carries no image: the diagrams are doc reference,
  and the flow one is a sketch, not a finished flowchart. Export recipe that
  works: every label `html=0` with **no** `whiteSpace=wrap`, plus
  `--embed-diagram --theme dark`. With `html=1` every label comes out as an
  embedded raster PNG plus draw.io's "Text is not SVG - cannot display" banner,
  and the default adaptive theme writes `light-dark()` colours that flip the
  label colour against the dark card. Box widths are measured against the
  widest label with the font fontconfig resolves `Helvetica` to.
- Distribution, decided this round: **local install, nothing published.** `pyproject.toml`
  already carried the console script (`edge-caching = edge_caching.__main__:cli`) and
  `version 0.1.0` (mirrored by `edge_caching.__version__`); this round adds
  `[tool.setuptools.data-files]` for `share/applications/edge-caching.desktop` and
  the icon at `share/icons/hicolor/{scalable,48x48,256x256}/apps/edge-caching.*` -
  the launcher file the user asked for, so the app shows in KDE's application
  menu. Measured: the built wheel holds them as
  `edge_caching-0.1.0.data/data/share/...` and a prefix install lands them at
  `<prefix>/share/applications` and `<prefix>/share/icons/...`, which is where
  the launcher reads (`~/.local/share/applications` for a user install;
  `update-desktop-database` is installed here, `gio launch` exists). **A
  `pip install --user` is refused by Arch** - its Python is marked
  externally managed (PEP 668) - so the decided install is
  `python3 -m pip install --user --break-system-packages .`, the user's own
  call ("I know what I'm doing": the app has no dependencies, so no system
  package is replaced). Measured with `PYTHONUSERBASE` set to a scratch folder
  so nothing touched the home directory: such an install writes
  `bin/edge-caching`, `share/applications/edge-caching.desktop` and
  `share/icons/hicolor/...` under that base, so **the launcher file and its
  icon need no manual copy** - only `update-desktop-database` and the
  `Exec=` line. (`pipx` was rejected: it keeps data files inside
  `~/.local/pipx/venvs/<name>/share/...`, where no launcher looks.) The
  desktop session's PATH has no `~/.local/bin` (measured: `/etc/profile`
  appends only `/usr/local/bin`, personal PATH edits are in `.bashrc`, and pip
  warns about the script folder itself), so the **installed copy** of the
  launcher file gets an absolute `Exec=` while the tracked one stays
  `Exec=edge-caching` - no machine path is ever committed. **No PyPI**:
  publishing would fire the release-cut rules at once (version, annotated tag,
  first `CHANGELOG.md` entry) for a tool whose only user is its author. **No
  Flatpak**: flatpak can grant USB (`--device=usb` since 1.15.11, plus a per
  device "USB portal"), but the sandbox would need libmtp and `kdialog`/`zenity`
  inside it, the device node's permissions still come from the host's udev rules,
  and `XDG_DATA_HOME` moves, putting the backup store in `~/.var/app/...`.
  The icon is this repository's own drawing (a saved-location marker with a cache
  box, the window's palette), so no attribution line is owed.
- Window and taskbar icon, decided this round: the mark is the app's own, not
  Tk's feather, and `gui.install_icon` hands **every** raster size it finds to
  `wm iconphoto ... -default` so the window manager picks one for the screen
  DPI. Measured on this Tk: a bare file name is refused (`can't use "...png"
  as iconphoto: not a photo image`), so each PNG becomes a `tk.PhotoImage`
  first, and the images are kept referenced on the root or Tk frees them and
  the icon blanks. Tk **8.6 reads no SVG** (SVG arrives with Tk 9.0), so the
  SVG stays the master and the rasters are tracked: **16, 32, 48, 64, 128,
  256** beside `share/icons/hicolor/scalable`, each rendered straight from
  the 64-unit SVG by `rsvg-convert -w N -h N` - a **build-time** tool, no
  runtime dependency added, `magick`'s resize never used. Measured quality
  check without looking: `magick identify -format %k` - 37 colours at 16x16,
  305 at 256x256, where the 256x256 this repository shipped had **2627**: an
  upscale, which is what read as blurry, so the whole ladder was rebuilt.
  `_icon_roots` order: the source checkout's `share/`, then
  `XDG_DATA_HOME` (else `~/.local/share`), `site.USER_BASE/share`,
  `sys.prefix/share`, so a run from the repository uses the tracked icons
  and **an install predating the new rasters keeps the old ones until it is
  re-installed**. A missing icon is **silent** - cosmetic, so nothing goes to
  the status line and the window keeps Tk's own. The window is named for the
  launcher file, `tk.Tk(baseName="edge-caching", className="edge-caching")`,
  because 8.6 has no `wm class` subcommand (measured: its `wm` list runs
  `iconbitmap`..`iconwindow`) and `winfo_class` reads `Edge-caching`; what the
  desktop makes of that name cannot be measured headless, since under Xvfb
  Tk maps no X window at all (measured: `xwininfo -tree -root` gives the root
  window `0 children`), so the taskbar is checked by eye.
- The mark itself, redrawn this round at the user's request: the light-blue
  diamond that used to sit behind the cache box is **gone** (it clashed with the
  table's green, and `#8be9fd` is the row colour for *stays*), the rounded square
  became a **hexagon** with the same `#44475a` border on the same `#282a36`
  backing, and the green cache box got larger (34x28 in the 64-unit drawing where
  it was 28x23). Still this repository's own drawing in the window's palette, so
  no attribution line is owed. **The whole raster ladder was rebuilt from the new
  SVG**, not resized: `rsvg-convert -w N -h N` into 16, 32, 48, 64, 128 and
  256, and `magick identify -format %k` is the check that no size came back an
  upscale (57 colours at 16x16, 418 at 256x256).
- `CONTRIBUTING.md` states the device gate in the current sync model's terms
  (the table and its Keep box), not the old pocket-query wording: nothing may
  delete a saved location just because the loaded list omits it.
- Git: the working branch is **`master`** - commit there directly, no feature branch
  needed. Do not rewrite its history: no rebase, no force-push, no amend once a
  commit is on `master`. Milestones get **annotated** tags; `FirstProto` marks the
  first working prototype (the table-based GUI, verified on the unit). No tag is
  created yet, decided this round: the milestone tag is held until a release is
  cut, so do not re-create one from history.
  The history was squashed to one root commit **before the first push**, so nothing
  published predates it. A rewrite of published history is never started here on
  its own: when the user asks for one, write a bundle of the branch first
  (`git bundle create _gitignored/pre-rewrite-<date>.bundle master`) so it stays
  recoverable, and push it with `--force-with-lease`. Every commit carries the
  co-author trailer `UR-025 <UR-025@binary-6.de>`, and this repository is public:
  a commit message describes what the code does, never how it was written.
- CHANGELOG.md stays empty until a release is cut: until then the record is the
  commit messages, this file, and the reference directory's `notes/qa-round-N.md`.
  Write the entry at release time from what actually shipped.

## Open questions

These are not settled; do not resolve them by assumption. See the current Q&A round in the
reference directory.

- The real capacity limit: **Parked by decision** - 100 saved locations is the
  cap in force (see the Capacity decision), the ceiling is not being measured
  and the app's refusal is what the user wants.
- Three device reports are open and **not reproduced**, so nothing was fixed
  for them by guessing: (a) saved locations missing from the table after a
  read, even ones this app wrote; (b) deleting more than ~90% of the read
  list refused at publish with a byte-range-shaped error; (c) deleting the
  whole list refused at publish. All 24 `Locations.fit` files kept under
  `_gitignored/device-run/` parse message by message and round-trip byte-
  identical through the writer, so none of the three is reproducible from the
  local artifacts. The diagnostics in the Publish failure diagnostics bullet
  exist to capture them: run a GUI session from a terminal with
  `EDGE_CACHING_MTP_DEBUG=1`, do read -> load list -> uncheck the rows ->
  Apply, and paste the status line - it now carries the byte count, the record
  count, libmtp's own error stack, what the inbox held after the failure and
  the backup to restore. For (a) the line also says when the file's record
  count and the table's row count differ, which is the duplicate-Name route.
  The old frame-scan parse was the leading suspect for (a) and is gone.

## Contribution rules

See `CONTRIBUTING.md` and `CODE_OF_CONDUCT.md` for human contributors; the git rules above
apply to agents.

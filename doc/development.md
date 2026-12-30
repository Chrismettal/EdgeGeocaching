# Development notes

The decision record is [`../AGENTS.md`](../AGENTS.md): what was measured, what
was chosen and what is deliberately left open. This file is the practical side:
environment, a device run, the artifacts a run leaves, and the work deferred by
decision.

## Environment

* Python 3.11 or newer (developed on 3.14) with tkinter; the GUI is part of
  the app from the first round, not a later layer, and a richer toolkit than
  `tkinter`/`ttk` is expected later, not now.
* libmtp as a **system** library (1.1.23 on the host everything was measured
  with), reached through `ctypes`. No Python packages are needed at runtime,
  and no Garmin SDK is used or shipped - see
  [fit-format.md](fit-format.md) for the licensing rule. The loader asks for
  `libmtp.so` and then `libmtp.so.9`, so the **runtime** package is enough:
  Debian's `libmtp9t64` and Fedora's `libmtp` carry the versioned soname
  (and the device rules with them), while only `libmtp-dev` / `libmtp-devel`
  add the header and the unversioned link, neither of which the app uses.
* Dialog tools are **optional**: `kdialog` (KDE) or `zenity` (GNOME) is spawned
  for the two file pickers, the one save dialog and the three confirmations,
  tk's own dialog being the fallback when neither is installed. Nothing installs
  either one. Measured on the development host (KDE): **both** are present -
  `/usr/bin/kdialog`, kdialog 26.12.0, and `zenity` 4.2.2 (Arch package
  `zenity`) - so kdialog is the tool the chain uses here. It is packaged
  under that same name for Debian/Ubuntu, Fedora and openSUSE; the KDE
  file manager's CLI cannot return a path, so it is not in the chain, and
  zenity has no start-directory option - only `--filename` - so the backup
  store is pre-opened only when `kdialog` is the tool in hand. For the
  **save** dialog the `.gpx` export opens: kdialog's option is
  `--getsavefilename [startDir] [name or mimetype filter]`, and the first
  argument may be a **file** path, which is what pre-fills KDE's name box -
  measured to draw a dialog (under a 2 s `timeout` it waits, exit 124).
  zenity's route is `--file-selection --save --filename=<path>` ("Activate
  save mode" plus "Set the filename", both from `--help-file-selection`), so
  the folder travels inside that filename and a remembered export folder
  works on GNOME too; that same help marks `--confirm-overwrite`
  "DEPRECATED; does nothing", so no prompt of the tool's is relied on. The
  folder chooser this export used to have is gone by decision, and the
  `--getdir` the code asked for before it is not an option this kdialog
  has: asking for it prints `kdialog: Unknown option 'getdir'.` and exits
  1 with nothing on screen, which is the refused pick this round was
  fixing. `picker.py` asks the tool's own help (`kdialog --help`,
  `zenity --help-file-selection`) before it chooses a tool, so a tool
  without the option a dialog needs is passed over instead of faking a
  cancel.
* The Edge plugged into this machine with its USB cable, in MTP mode. If a
  KDE MTP service is holding the unit, the app says so and tells you what to
  do: it never stops anything for you.

Windows support is deferred for this round; the device layer keeps its code
portable beyond the Linux transport, but nothing else is written for Windows.

## Running it, and what is deliberately not there

```sh
python3 -m edge_caching --cache-list "/path/my caches.loc" "/path/one cache.gpx"
```

`--cache-list` takes any mix of `.loc` and `.gpx` files and only preloads them.
There is **no headless apply**: the plan-and-confirm step lives in the GUI,
because every device mutation is gated by a human looking at the table.

## Packaging, and what is deliberately not distribution

`pyproject.toml` exists and is the whole packaging story this round: name
`edge-caching`, `version` `0.1.0` (mirrored by `edge_caching.__version__`),
no runtime dependencies, console script `edge-caching =
edge_caching.__main__:cli`, and `[tool.setuptools.data-files]` installing
`share/applications/edge-caching.desktop` and the icon under
`share/icons/hicolor/{scalable,16x16,32x32,48x48,64x64,128x128,256x256}/apps`.
Measured: the built wheel carries them as
`edge_caching-0.1.0.data/data/share/...`, and `pip install` puts them at
`<prefix>/share/applications` and `<prefix>/share/icons/...`.

Why it stops there:

* **No PyPI release** by decision: a published release would mean the version
  bump, the annotated milestone tag and the first `CHANGELOG.md` entry all at
  once (see the git rules), for a tool whose only user is its author.
* **No Flatpak**: flatpak does allow a USB device (`--device=usb`, since 1.15.11,
  and a per-device "USB portal"), but the sandbox would still need libmtp inside
  it, `kdialog`/`zenity` inside it for the dialogs, and the device node's
  permissions come from the host's udev rules either way; `XDG_DATA_HOME` also
  moves, so the backup store would sit in `~/.var/app/...`. Costs, no gain.
* **How it is installed by its author:** Arch refuses `pip install --user`
  (externally managed, PEP 668), so on this machine the command needs
  `--break-system-packages`. The app has no dependencies, so no system package
  is replaced, and `README.md` deliberately states the plain
  `pip install --user .` alone. Measured with `PYTHONUSERBASE` pointed at a
  scratch folder (nothing went near the home directory), such an install puts
  `bin/edge-caching`, `share/applications/edge-caching.desktop` and the icons
  in `share/icons/hicolor/...` under that base - the launcher file and its
  icon need no manual copy. (`pipx` would install the command but keeps the
  data files inside `~/.local/pipx/venvs/<name>/share/...`, where no desktop
  launcher looks; not used.)
* pip itself warns the script folder is not on PATH, and the desktop session's
  PATH has no `~/.local/bin` (measured: `/etc/profile` appends only
  `/usr/local/bin`, the personal PATH edits live in `.bashrc`), so the
  launcher file **in its installed copy** gets the absolute path in `Exec=`;
  the file tracked here keeps the generic `Exec=edge-caching`, which is what
  a system install would need. No machine path is ever committed.

## The app's icon, and how its rasters are made

The SVG in `share/icons/hicolor/scalable/apps` is the master drawing, but
**Tk 8.6 reads no SVG** (measured on this host: SVG support arrives with Tk 9.0),
so the window gets its mark from PNG rasters beside it. They are made straight
from the SVG, one size at a time - never resized from another PNG:

    cd share/icons/hicolor
    for n in 16 32 48 64 128 256; do
      mkdir -p "${n}x${n}"/apps && rsvg-convert -w "$n" -h "$n" \
        -o "${n}x${n}"/apps/edge-caching.png \
        scalable/apps/edge-caching.svg
    done

`rsvg-convert` is a **build-time** tool here, not a runtime dependency: the
rendered files are what the repository tracks, so the app still needs nothing
but tkinter and libmtp. How to tell a good raster from a bad one without
looking at it: count colours. Flat shapes plus antialiasing give a low count
(37 at 16x16, 305 at 256x256); `magick identify -format %k` reported **2627**
on the 256x256 this repository used to ship, which is an upscale, and that is
what looked blurry in the taskbar. `magick`'s own resize is the wrong tool for
the same reason - it blurs an already-rasterised image instead of re-drawing
the vector.

What the mark is now, and why: a **hexagon** badge with a cache box in it, in
the window's palette - `#282a36` inside a `#44475a` border, the box `#50fa7b`.
The light-blue diamond that used to sit behind the box is gone: at small sizes
it read as `#8be9fd`, the colour the table uses for a saved location that
*stays*, and the two clashed. Any change to the SVG means re-running the loop
above and reading the counts again: the redraw came out 57 colours at 16x16
and 418 at 256x256.

At runtime `edge_caching.gui.install_icon` hands **every** size it finds to
`wm iconphoto ... -default`, so the window manager takes the one that fits the
screen DPI. Two measured details of that call on this Tk:

* a bare file name is refused - `can't use "...png" as iconphoto: not a photo
  image` - so each raster becomes a `tk.PhotoImage` first;
* the image list is kept referenced on the root widget, or Tk frees the images
  and the icon goes blank.

The folders it searches, in order: the source checkout's own `share/`, then
`XDG_DATA_HOME` (else `~/.local/share`), `site.USER_BASE/share` and
`sys.prefix/share` - the same store rule as `edge_caching/backups.py`. That
order is
deliberate: running `python3 -m edge_caching` from the repository uses the
icons tracked here, and an installed copy uses what was installed with it, so
**an install made before the rasters changed keeps the old ones until it is
re-installed**. A missing icon is silent: it is cosmetic, so the status line
stays about the device and the window simply keeps Tk's feather.

The window is also *named* after the launcher file:
`tk.Tk(baseName="edge-caching", className="edge-caching")`, because 8.6 has no
`wm class` subcommand (measured: its `wm` list runs `iconbitmap`..`iconwindow`)
and the constructor is the only route. What the desktop does with that name -
matching the window to `edge-caching.desktop` and its `Icon=` key - cannot be
measured headless: under Xvfb Tk maps no X window at all (`xwininfo -tree
-root` gives the root window `0 children`), so the taskbar and titlebar are
checked by eye on the real desktop.

## No test suite this round

Decided: nothing is automated against the app. The loop is verified by hand in
the GUI against the unit until it is right, and the suite that comes later
orchestrates the GUI and the device in one loop. `tests/` is gone entirely,
fixture included: no sample cache list is tracked any more, so the file a
headless experiment or a device run needs is copied in by hand and stays
untracked: `.gitignore` keeps `*.loc`, `*.gpx` and `*.fit` out of the tree.

Nothing that is committed may reveal the near-home pocket query, and no
`.fit` dump is ever tracked: device dumps live in `_gitignored/device-run/`
and are read by hand. `_gitignored/` scratch directories are created locally
as needed and stay ignored.

## A device run

Build order, still the rule: a **read-only device run comes first** - plug the
Edge in, list `GARMIN/Locations/`, download the device's own saved-locations
file, record what it actually contains - and only then is code written against
those measurements. Every layout, folder id and error code in
[device-mtp-notes.md](device-mtp-notes.md) came from such a run.

Artifacts a run leaves behind, all readable without touching the device:

* the candidate file the run wrote, kept under a temporary `.fit` name;
* the file the unit held before Apply, in the backup store
  `~/.local/share/edge-caching` (or `$XDG_DATA_HOME`/edge-caching), at most 10
  kept, named `2026-12-06-1510-before-20caches.fit` so the picker sorts by time;
* the device dumps under `_gitignored/device-run/`.

### Reproducing a report that is not understood yet

A report about the device is worth a device run, not a guess, and the run
now prints enough to be read on the screen. Start the app from a terminal so
libmtp's own side of a transfer is visible:

```sh
EDGE_CACHING_MTP_DEBUG=1 python3 -m edge_caching
```

Then do the loop the report describes - **Read from Edge**, import the list,
uncheck rows, **Apply**, confirm - and read the status line: it carries the
bytes the app offered, libmtp's error stack, what the inbox held after the
failure, and the backup to send back if the delete already happened. Anything
it says about the file this app wrote can be checked without the unit: the
candidate `.fit` is kept, so open a Python prompt in this repository and read
it back - `LocationsFile(open(path, "rb").read())` gives `problems`, `notes`,
the record count, and every record's fields and bytes.

For a file the unit sent, the same check runs on the dump: parse it message by
message and compare. `notes` non-empty means this module stopped somewhere in
that block, and that is the finding a missing-saved-location report needs; an
empty `notes` and a record count that is one per saved location means the file
was read whole and the cause lies elsewhere.

## The diagrams in `doc/`

`design-diagram.svg` and `sync-flow.svg` are draw.io exports, and the only
file kept per diagram: the export carries the diagram in the SVG's
`content` attribute, so it re-opens in draw.io and renders as-is. They are
kept in `doc` as reference, not put in front of a user in the README, and
the flow one is a sketch rather than a finished flowchart.

To export without the file turning into a pile of raster images, the recipe
that worked:

```sh
drawio --export --embed-diagram --theme dark --format svg \
    --output diagram.svg diagram.drawio
```

* every label carries `html=0` and **no** `whiteSpace=wrap`: that is the one
  combination that exports as native `<text>`; `html=1` produced 21 embedded
  PNGs and draw.io's "Text is not SVG - cannot display" banner;
* `--theme dark` fixes the palette instead of emitting draw.io's adaptive
  `light-dark()` values, which would flip label colour against the dark card;
* box widths were measured against the widest label with the font fontconfig
  resolves `Helvetica` to, so nothing overflows.

## Deferred by decision, not open bugs

* **Only traditional caches** are handled: the list's `<type>` is read and
  ignored, so a multi or mystery cache is pushed at its declared point under
  the plain geocache code. Their sub-locations need their own naming rule
  (`-1`/`-2` per location, `-S` for a solved mystery point) and a plan that
  reports them instead of pushing one point silently.
* **Parking and reference points** are out of the app - the pseudo-codes
  (`PKxxxxx`, `R0xxxxx`) and the answer point a mystery download carries
  (`AB…`) are reported on the status line and never pushed - and so is the
  `-wpts.gpx` companion file, which holds only those and is refused by name.
* A richer GUI than tkinter, and a headless apply gate for whenever a test
  genuinely needs one.
* The capacity ceiling: **100 saved locations is the cap in force**, not a
  measured device limit. Do not raise it without a measurement, and never
  describe 100 as the device's limit.
* `CHANGELOG.md` stays empty until a release is cut; until then the record is
  the commit messages, this `doc/` folder and `AGENTS.md`.

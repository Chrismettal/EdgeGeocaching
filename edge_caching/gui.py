"""The GUI: tkinter, a **table** of saved locations plus one status line.

The table is the plan: one row per geocache code (and one per foreign device
record), a box per row, and three colours - cyan stays, green goes in as new,
red is deleted or withheld. Every device mutation is still gated: nothing writes
until the table has been looked at and the user has said yes.

Why the shape is this way (measured facts and decisions, see ``AGENTS.md``):

* Presence in a loaded list file (``.loc`` or ``.gpx``) decides nothing on
  its own: a device row survives unless its box is unchecked, so an
  accidentally short list cannot delete saved locations. Unchecking a row
  only a list holds keeps it out of the file - one column, one click,
  both directions.
* The write goes to the inbox ``GARMIN/NewFiles/Locations.fit`` after the unit's
  ``GARMIN/Locations/Locations.fit`` object is deleted and the delete verified:
  measured on this Edge, the inbox file **merges**, so without the delete a
  red row would survive. The device absorbs the inbox file at its next boot,
  so the run ends with an instruction to unplug.
* The device is only connected on an explicit action. A process that connected
  and listed the unit straight after a replug crashed the Edge, so nothing here
  auto-connects, watches, or re-reads on a timer; a session is synchronous and
  the freeze it causes is accepted.
* Import, Apply and Restore are greyed out until the unit has been read, and
  the label at the right end of the button row says "Connected" or
  "Not connected - Read required": the window itself enforces reading the Edge
  first. After a send every button goes grey and the label reads "List sent,
  unplug Edge". The window opens at three times the size its own content asks
  for, so the measured table has room and is never squeezed into the column
  widths.
* A KDE MTP service holding the device is reported with an instruction. This app
  never stops it and never closes the user's file manager.
* Before Apply replaces the device's file, that file is copied to the app's
  backup store (at most 10 kept), and **Restore backup** sends one back over the
  same delete-then-push route. The store is the rollback: verified on the unit,
  a delete plus an inbox push left exactly the new list on the screen.
* After the push the run ends: the file was rendered, re-parsed and CRC-checked
  before it was sent, and the delete was verified in the same session. Nothing
  here re-reads the unit to confirm the boot took the file.
* Reports are one line under the buttons, rewritten by the next action: the
  debug box that held them is gone by decision, so no report is multi-line and
  nothing the window says needs scrolling. Why the write takes the route it
  does lives in ``doc/how-it-works.md``, not in the window.
* A saved location can also be written **out** to a ``.gpx`` of its own, one
  row at a time: right-clicking a row posts a menu that stays on screen until
  its one item is clicked, the desktop's own tool picks the folder, and the
  file carries the code, the point and the
  Comments text the unit holds - nothing a list would have rewritten, and
  nothing the unit does not know. Decided with the feature: individual files
  only, so no click can quietly produce a folder of them.
* The window is **always dark**: tkinter has no dark mode to turn on (Tk 8.6's
  themes are all light, and Tk 9.0's ``appearance`` attribute does nothing on
  X11), so :mod:`edge_caching.theme` draws the whole window in Dracula's
  palette through ``clam``. The three row colours are the same three meanings
  in new hues: a staying row is cyan, a new one green, an out one red.
* The two file pickers and the three yes/no confirmations are **not drawn by
  tkinter**: :mod:`edge_caching.picker` asks the desktop's own dialog tool
  (``kdialog`` on KDE, ``zenity`` on GNOME), so they look like the rest of the
  user's desktop, and Tk's dialog is only the last resort where none is
  installed. **Import List** offers both cache-list extensions and takes
  several files in one dialog, because one session may plan a pocket-query
  ``.gpx``, a ``.loc`` list and a single cache download together. Cancel
  is reported on the status line, never as an error.
* A row can also be written **out**: right-click opens a menu over it that
  stays on screen until its one item is clicked, and that item opens a **save
  dialog** - the file name this app would use is already in it, the folder
  comes from where the user points - and writes that saved location as a
  single-cache ``.gpx`` of its own: the code, the point and the Comments text
  the unit holds, nothing invented. One row per run by decision, no **Export**
  button, and no device session: the table's data is what is written.
"""

from __future__ import annotations

import os
import site
import sys
import tempfile
from pathlib import Path

import tkinter as tk
from tkinter import ttk
from tkinter import font as tkfont

from . import backups, gpx, picker, sync, theme
from .device import Device, DeviceError, edge_on_bus
from .fit import FitError, LocationsFile
from .lists import ListError

DEVICE_FILE = "Locations.fit"
DEVICE_FOLDER = ("Garmin", "Locations")
INBOX_FOLDER = ("Garmin", "NewFiles")

#: The app's own mark: the SVG at ``share/icons/hicolor/scalable`` and the
#: PNG rasters rendered from it, named ``edge-caching.png`` like the launcher
#: file. Tk 8.6 reads no SVG (only Tk 9.0 can, measured on this host), so the
#: window's icon comes from the rasters; the ladder is what the hicolor spec
#: and a hidpi taskbar ask for.
ICON_NAME = "edge-caching.png"
ICON_SIZES = ("16x16", "32x32", "48x48", "64x64", "128x128", "256x256")
ICON_SUBPATH = ("icons", "hicolor")

#: Slack added to a measured column width: cell padding, plus the difference
#: between the tk default font and whatever the ttk theme draws the cells in.
COLUMN_PAD = 14

#: The one connection label, bottom right, at button height. "Connected" means
#: this session has read the unit; the MTP session itself closes with the action
#: that opened it (see the device hazard in ``AGENTS.md``).
LINK_ON = "Connected"
LINK_OFF = "Not connected - Read required"
LINK_SENT = "List sent, unplug Edge"
LINK_READING = "Connecting.."

#: Each label text comes with the colour that means it (see ``theme``).
LINK_STYLE = {LINK_OFF: "off", LINK_ON: "on", LINK_SENT: "sent",
              LINK_READING: "reading"}

#: How long the sent state waits before looking at the bus again (milliseconds).
#: The one timer in this app; see ``App.watch_unplug``.
UNPLUG_POLL_MS = 1000


def _tmpfit(prefix: str) -> str:
    """A named temporary ``.fit`` file, opened by name only.

    Kept, not deleted: the file this app writes is the artifact a run leaves
    behind, read by hand to see what was sent.
    """

    handle, path = tempfile.mkstemp(suffix=".fit", prefix=prefix)
    os.close(handle)
    return path


def _describe(item: dict) -> str:
    """One device object as the status line names it: a folder gets no size.

    The size is here because a send that the Edge refuses is worth reading
    against what the inbox ends up holding - see
    :meth:`Controller._sent_note`.
    """

    text = item["name"]
    if item["filetype"] != 0:
        text += f" ({item['filesize']} bytes)"
    return text


def _icon_roots() -> list[Path]:
    """Where an installed ``edge-caching.png`` can be, likeliest first.

    The same store rule as :mod:`edge_caching.backups` (`XDG_DATA_HOME` wins),
    plus the two install schemes ``AGENTS.md`` decided: a ``--user`` install
    puts the data files under ``site.USER_BASE``, a prefix install under
    ``sys.prefix``. A source checkout is the first candidate, so running
    ``python3 -m edge_caching`` from the repository finds its own rasters.
    """

    data_home = os.environ.get("XDG_DATA_HOME")
    candidates = [Path(__file__).resolve().parent.parent / "share"]
    candidates.append(Path(data_home) if data_home
                      else Path.home() / ".local" / "share")
    if site.USER_BASE:               # None when user installs are disabled
        candidates.append(Path(site.USER_BASE) / "share")
    candidates.append(Path(sys.prefix) / "share")
    roots: list[Path] = []
    for candidate in candidates:
        resolved = candidate.resolve()
        if resolved not in roots:
            roots.append(resolved)
    return roots


def icon_files() -> list[Path]:
    """The app's mark as PNG rasters, smallest first.

    The first root holding any is the install this run came from, so that
    root's whole ladder is what goes to the window manager. Empty when none
    is found: the SVG beside them is no use to Tk 8.6.
    """

    for root in _icon_roots():
        found = [root.joinpath(*ICON_SUBPATH, size, "apps", ICON_NAME)
                 for size in ICON_SIZES]
        hits = [path for path in found if path.is_file()]
        if hits:
            return hits
    return []


def install_icon(window: tk.Tk) -> None:
    """Give the window its own mark instead of Tk's feather.

    ``wm iconphoto`` handed a file name is refused by this Tk ("not a photo
    image", measured), so every raster is made a ``tk.PhotoImage`` first and
    all sizes go over in one call: the window manager takes the one that suits
    the screen, and ``-default`` lets the windows this one opens carry the same
    mark. The images are kept referenced on the root, or Tk frees them and
    the icon goes blank. Nothing here reports a miss: an icon is cosmetic, so
    a missing file leaves the window exactly as it is today.
    """

    paths = icon_files()
    if not paths:
        return
    try:
        images = [tk.PhotoImage(master=window, file=str(path))
                  for path in paths]
        window.tk.call("wm", "iconphoto", window._w, "-default",
                       *[str(image) for image in images])
    except tk.TclError:
        return
    window.edge_caching_icons = images


class Controller:
    """Session state, no tkinter: the table, what Apply does, nothing else."""

    def __init__(self):
        self.table = sync.Table()
        self.device_name = None
        self.inbox = []          # what the inbox holds, as last listed
        self.pending = None      # (LocationsFile, local path) awaiting Apply
        self.last_export_dir = ""  # folder of the last ``.gpx`` this run wrote

    # --- the table --------------------------------------------------------

    def load_cache_lists(self, paths) -> str:
        """Append every picked file - ``.loc`` or ``.gpx`` - to the table.

        Repeatable, so one session can mix a pocket-query ``.gpx``, a ``.loc``
        list and a single cache download into one table: a code several of them
        carry takes the last file's values, see
        :meth:`sync.Table.add_list`. A file that does not load is named and
        does not stop the others; when none of them loaded, the reason is raised
        instead of reported as a success.
        """

        loaded, refused = [], []
        for path in paths:
            try:
                loaded.append(self.table.add_list(path))
            except (ListError, OSError) as error:
                refused.append(f"{os.path.basename(path)}: {error}")
        if not loaded:
            raise ListError("; ".join(refused) if refused
                            else "no file was loaded")
        if len(loaded) == 1:
            line = sync.load_line(*loaded[0])
        else:
            line = (f"{len(loaded)} file(s) loaded: "
                    + ", ".join(f"{name}: {caches} caches, {new} new"
                                for name, caches, new, _onto, _other in loaded))
        if refused:
            line += " | refused: " + "; ".join(refused)
        self.pending = None
        return line

    def set_device(self, file: LocationsFile):
        """Rows for a device file this session read. Nothing is written.

        Returns the number of saved locations that file held, the number the
        status line shows after a read.
        """

        line = self.table.set_device(file)
        self.pending = None
        return line

    def toggle(self, index: int):
        """A click in the box column: the row goes in or out of the file."""

        row = self.table.toggle(index)
        if row is None:
            return "no such row"
        self.pending = None
        where = "in the file" if row.include else "out of the file"
        return f"{row.key}: {where} - {self.table.prompt()}"

    def prompt(self) -> str:
        return self.table.prompt()

    # --- one saved location out to disk ---------------------------------

    def gpx_missing(self, index: int) -> str:
        """Why one row cannot be exported, "" when it can.

        The window asks this **before** the save dialog: a greyed menu item
        says "nothing to save here", and a dialog that opens and then explains
        itself is exactly what that item exists to avoid. This is the one home
        of the sentence, so the greyed item and the refusal cannot disagree.
        """

        rows = self.table.rows
        if not 0 <= index < len(rows):
            return "no such row: the table changed under the click"
        if rows[index].device is None:
            return (f"{rows[index].key} is not on the device: it came from "
                    f"{rows[index].source}, a file you already have")
        return ""

    def gpx_suggestion(self, index: int) -> str:
        """The file name the save dialog starts with for one row.

        This app's own name for the row - ``<code> - <cache name>.gpx``,
        see :func:`edge_caching.gpx.file_name` - so accepting the suggestion
        costs one click and typing over it stays free. Empty for a row the
        unit does not hold: that item is greyed, and a name is not asked
        for something this app refuses to write.
        """

        rows = self.table.rows
        if not 0 <= index < len(rows) or rows[index].device is None:
            return ""
        return gpx.file_name(rows[index].device.code
                              or rows[index].device.name,
                              rows[index].device.description)

    def save_gpx(self, index: int, path: str) -> tuple:
        """One row of the table as a ``.gpx`` file of its own, written to
        ``path``.

        Only a row the **unit** holds exports, and what is written is the
        device's own record - its Name, point and Comments - not the values a
        loaded list would have rewritten: the point of the export is to keep
        what is on the Edge, and a row that only a list names is a cache that
        is already a file in the user's hands. Decided with the feature, one
        row per run: there is no "export the table" action, because a whole
        folder of files made by a click nobody looked at is what the Keep box
        exists to prevent. No MTP session is opened: this writes the table's
        data, nothing is read from or sent to the device.
        """

        reason = self.gpx_missing(index)
        if reason:
            raise sync.SyncError(reason)
        row = self.table.rows[index]
        return gpx.write_cache(path, row.device.code or row.device.name,
                               row.device.lat, row.device.lon,
                               row.device.description)

    # --- device ------------------------------------------------------------

    def read_device(self):
        """Download ``GARMIN/Locations/Locations.fit`` and parse it. Read-only."""

        device = Device.connect()
        try:
            self.device_name = device.describe()
            items = device.listing()
            locations = device.resolve_folder(*DEVICE_FOLDER, items=items)
            inbox = device.resolve_folder(*INBOX_FOLDER, items=items)
            self.inbox = device.children_of(inbox["item_id"], items)
            wanted = [
                k for k in device.children_of(locations["item_id"], items)
                if k["name"] == DEVICE_FILE
            ]
            if not wanted:
                raise DeviceError(
                    "no Locations.fit inside GARMIN/Locations; refusing to guess "
                    "where the saved locations are")
            path = _tmpfit("Locations-")
            device.get_file(wanted[0]["item_id"], path)
        finally:
            device.close()
        file = LocationsFile.read(path)
        rows = self.set_device(file)
        # the shape of what was read is part of the line: a read that showed
        # fewer rows than the file holds records, a file this module could not
        # walk to its end, or a name held twice are all things the user has to
        # be able to see on the screen, because each is a saved location that
        # would otherwise sit on the unit and never reach the table.
        line = (f"{rows} saved locations read from {self.device_name} "
                f"({os.path.getsize(path)} bytes)")
        if file.notes:
            line += " | " + "; ".join(file.notes)
        repeats = file.duplicate_names()
        if repeats:
            line += (f" | {len(repeats)} name(s) this file holds more than once: "
                     + ", ".join(repeats[:5]))
        held = sum(1 for row in self.table.rows if row.device is not None)
        if held != rows:
            line += (f" | {rows} records became {held} row(s): this file holds "
                     f"the same name more than once, and the table has one row "
                     f"per name")
        if self.inbox:
            line += (" | inbox holds: "
                     + ", ".join(_describe(item) for item in self.inbox))
        if rows:
            # where the one route out of the window is, since the status line
            # is the only place the window can say it
            line += " | right-click a row, then click the item to save it"
        return line

    def inbox_holds_saved_locations(self):
        """True when the inbox already carries a Locations.fit to be absorbed."""

        return any(k["name"] == DEVICE_FILE for k in self.inbox)

    def clear_inbox(self):
        """Delete the inbox's Locations.fit. Only ever called after confirmation."""

        device = Device.connect()
        try:
            items = device.listing()
            inbox = device.resolve_folder(*INBOX_FOLDER, items=items)
            for item in device.children_of(inbox["item_id"], items):
                if item["name"] == DEVICE_FILE:
                    device.delete_object(item["item_id"])
        finally:
            device.close()
        self.inbox = []
        return "inbox cleared"

    # --- the file to send --------------------------------------------------

    def prepare(self):
        """Render the table's file and check it. Still nothing on the device.

        :meth:`sync.Table.build` renders, re-parses and re-checks the candidate
        (record count, CRC self-check) before it is offered for upload. A file
        that would come out identical to the one the unit holds stops here:
        decided, a run that changes nothing never opens a session, because it
        would still delete that file and cost a boot.
        """

        result = self.table.build()
        if sync.identical(result, self.device_file):
            raise sync.SyncError(
                "already in sync: the file this table would write is the file "
                "the unit holds")
        path = _tmpfit("Locations-out-")
        result.save(path)
        self.pending = (result, path)
        return path

    @property
    def device_file(self) -> LocationsFile | None:
        return self.table.device_file

    # --- write ------------------------------------------------------------

    def _delete_then_push(self, local_path: str) -> list:
        """The one route that writes: delete the unit's file, then send this.

        Measured on the unit (``AGENTS.md``): the inbox file **merges**, so a
        rewrite cannot drop a record, and the object in ``GARMIN/Locations``
        deletes cleanly - :meth:`Device.delete_file` re-lists the folder and
        refuses to push while the name is still there, because a silent failure
        would merge the new file into the records that were meant to die. The
        inbox is resolved after the delete, because ids shift when objects go
        away, and its contents are read again after the send so the status line
        reports what is really on the unit now. Both steps run in one session,
        closed here: no session outlives the action that opened it.
        """

        device = Device.connect()
        try:
            locations = device.resolve_folder(*DEVICE_FOLDER,
                                              items=device.listing())
            removed = device.delete_file(locations, DEVICE_FILE)
            inbox = device.resolve_folder(*INBOX_FOLDER,
                                          items=device.listing())
            device.send_file(local_path, inbox["item_id"],
                             inbox["storage_id"], DEVICE_FILE)
            self.inbox = device.children_of(inbox["item_id"],
                                            device.listing())
        finally:
            device.close()
        return removed

    def _sent_note(self, removed: list, backup, local_path: str) -> str:
        """The end of a write run: the send, the delete, the old file's name.

        Three facts on one line, because the status line is all the window
        has: by decision the run ends here - the file was rendered, re-parsed
        and CRC-checked before it was sent, and the delete was verified in the
        same session, so nothing re-reads the unit to confirm the boot took it.

        A fourth clause appears only when the inbox disagrees with the send.
        The listing is re-read inside the same session, so an inbox that no
        longer holds the name, or holds it at a different length, is worth
        saying out loud: it is the only sign this window has that a push did
        not land, and by decision nothing here opens a second session to look.
        """

        sent = os.path.getsize(local_path)
        landed = [item for item in self.inbox if item["name"] == DEVICE_FILE]
        if not landed:
            odd = (" | inbox holds no Locations.fit after the send: not proof "
                   "the device took the file")
        elif landed[0]["filesize"] != sent:
            odd = (f" | inbox holds {DEVICE_FILE} as {landed[0]['filesize']} "
                   f"bytes, {sent} were sent: read what was sent back by hand")
        else:
            odd = ""
        return ("sent"
                + " | "
                + (f"deleted object {'/'.join(map(str, removed))}"
                   if removed else "nothing to delete on the unit")
                + " | "
                + (f"old file kept as {backup.name}"
                   if backup else
                   "no backup: this session read no device file")
                + " | unplug the Edge to index the file"
                + odd)

    def _push_after_delete(self, path: str, backup) -> list:
        """Delete, then push - and say what the delete already cost if this fails.

        A push this Edge refuses happens *after* the unit's own file is gone,
        so a failure is not merely "nothing happened": the way back is the
        backup this run took, sent over the same route once the cable is out.
        The named backup is the whole point of the message.
        """

        try:
            return self._delete_then_push(path)
        except (DeviceError, FitError) as error:
            if backup is None:
                raise
            raise sync.SyncError(
                f"{error} | the device's own file was deleted before the push: "
                f"unplug the Edge, then send {backup.name} back with Restore "
                f"backup") from error

    def apply(self):
        """Send the file this table describes: delete the unit's, then push.

        Always deletes first, even when the table removes nothing: the inbox
        merges, so without the delete a stale record would survive (measured
        on the unit, see ``AGENTS.md``). The file the unit held is copied to
        the backup store before anything is touched.
        """

        if self.pending is None:
            raise sync.SyncError("nothing prepared: change the table and prepare "
                                 "first")
        path = self.pending[1]
        backup = self.backup_device_file()
        removed = self._push_after_delete(path, backup)
        self.pending = None
        return self._sent_note(removed, backup, path)

    def backup_device_file(self):
        """Copy the file this session read from the unit into the backup store.

        This is the whole file that would have to be re-sent to undo the run:
        the inbox merges, so a previous set of saved locations comes back only
        as another delete-then-push. The store keeps the newest 10 (see
        :mod:`edge_caching.backups`).
        """

        if self.device_file is None:
            return None
        return backups.keep(self.device_file.path,
                            len(self.device_file.records))

    def read_backup(self, path: str) -> LocationsFile:
        """Parse a stored file before it is offered to the device."""

        try:
            file = LocationsFile.read(path)
        except (FitError, OSError) as error:
            raise sync.SyncError(f"that backup cannot be read: {error}")
        if file.problems:
            raise sync.SyncError(
                "that backup does not add up: " + "; ".join(file.problems))
        return file

    def restore(self, path: str) -> str:
        """Send a stored whole file back: delete the device's file, then push.

        No table, no diff: a backup is already a whole file, and the route that
        replaces what is on the unit is the one measured there. The current
        state is backed up before the delete, when this session has read the
        device at all.
        """

        self.read_backup(path)  # refuses a stored file that does not add up
        backup = self.backup_device_file()
        removed = self._push_after_delete(path, backup)
        self.pending = None
        return self._sent_note(removed, backup, path)


class App:
    """The tkinter shell: the table, the buttons, one status line."""

    def __init__(self, root, controller=None):
        self.c = controller or Controller()
        self.root = root
        root.title("Edge Caching")
        # the app's own mark, from share/icons/hicolor: Tk's feather is what
        # a window with no icon gets, and it is what the taskbar shows then
        install_icon(root)
        # before a widget exists: everything this window draws is styled by
        # the app's own dark theme (see edge_caching/theme.py)
        self.style = theme.apply(root)

        # --- the table: one row per code, a box, three colours ----------
        # column id, heading, text anchor. Widths are measured per render
        # (see :meth:`fit_columns`): the tk Treeview has no autosize, and the
        # fixed widths this table used to carry made every column unreadable.
        self.columns = (("mark", "Keep", "center"), ("code", "Code", "w"),
                        ("name", "Cache name", "w"), ("lat", "Lat", "w"),
                        ("lon", "Lon", "w"), ("source", "From", "w"))
        frame = ttk.Frame(root)
        frame.pack(side="top", fill="both", expand=True)
        # selectmode="none" is the one thing that keeps a clicked row its own
        # colour: with it Tk's own treeview bindings only set focus, never a
        # selection, so the selected state can never paint a row (measured
        # under a private Xvfb: selection() comes back empty, where the default
        # selectmode puts the clicked row in it). A style mapping for
        # "selected" does not do this, and clearing the selection from a
        # widget binding does not either - ttk::treeview::Press selects after
        # the widget's own binding has run.
        self.tree = ttk.Treeview(frame, columns=[c for c, _, _ in self.columns],
                                show="headings", selectmode="none")
        self.font = tkfont.nametofont("TkDefaultFont")
        for column, heading, anchor in self.columns:
            self.tree.heading(column, text=heading)
            self.tree.column(column, stretch=False, anchor=anchor)
        # the three meanings, in the theme's dark-friendly hues
        self.tree.tag_configure("stay", foreground=theme.CYAN)
        self.tree.tag_configure("new", foreground=theme.GREEN)
        self.tree.tag_configure("out", foreground=theme.RED)
        bar = ttk.Scrollbar(frame, orient="vertical",
                            command=self.tree.yview)
        self.tree.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)
        # the box column only: a click elsewhere on a row does nothing
        self.tree.bind("<Button-1>", self.on_click)
        # the tree, not the rows, decides how much slack the columns share out,
        # so a resize re-measures them: the headings keep spanning the window
        self.tree.bind("<Configure>", lambda event: self.fit_columns())
        # one saved location out to disk as a ``.gpx`` of its own. The route
        # is a menu over the row under the cursor, because the export was
        # decided individual-only: no button, so nothing is greyed out, no
        # count is promised, and the action cannot be pressed by accident
        # while a folder of files is being made by hand. Left click stays the
        # Keep box, right click opens this - and the menu **stays on screen**
        # until a click on its one item takes it, the way every other menu on
        # the desktop behaves. Why ``tk_popup`` is not the route on this Tk,
        # and why the menu is posted on the right button's *release* rather
        # than its press, is written out in :meth:`on_right_release`.
        self.picked = None
        self.posted = False     # our menu is on screen, waiting for a click
        self.row_menu = tk.Menu(root, tearoff=0)
        self.row_menu.add_command(label="Save this row as .gpx",
                                  command=self.save_gpx)
        # the menu appears when the right button comes up, and the pick is the
        # next left click: on the menu itself (this app's handler, because
        # Tk's own menu bindings act only on an entry Tk has activated, which
        # needs the pointer to move over the menu first), or anywhere else
        # on the window, which closes the menu instead of touching a box
        self.tree.bind("<ButtonRelease-3>", self.on_right_release)
        self.row_menu.bind("<ButtonRelease-1>", self.on_menu_release)
        self.row_menu.bind("<ButtonRelease-2>", self.on_menu_release)
        self.row_menu.bind("<Escape>", self.close_menu)
        # **Escape** closes the menu wherever the keyboard focus is: measured
        # that an ``<Escape>`` on the menu closes it, and Tk propagates an
        # unhandled key event up to the root window, so the root carries the
        # same handler for the case where the menu does not hold the focus
        self.root.bind("<Escape>", self.close_menu)

        # --- the buttons: read the unit first, then the lists -------------
        # Import, Apply and Restore start greyed out: the window itself enforces
        # reading the Edge first, so no list is ever planned against a device
        # nobody looked at.
        buttons = ttk.Frame(root)
        buttons.pack(side="bottom", fill="x")
        self.gated = []
        self.buttons = []
        self.sent = False  # set_sent started the unplug poll; see watch_unplug
        for text, command, gate in (
            ("Read from Edge", self.read_device, False),
            ("Import List", self.pick_list, True),
            ("Apply", self.apply, True),
            ("Restore backup", self.restore_backup, True),
        ):
            button = ttk.Button(buttons, text=text, command=command)
            button.pack(side="left", padx=4, pady=4)
            self.buttons.append(button)
            if gate:
                button.state(["disabled"])
                self.gated.append(button)
            else:
                # the one button that is live before a read: what the window
                # re-enables when the sent state ends (reset_session)
                self.read_button = button
        # Clear is kept out of self.buttons on purpose: set_sent greys that
        # list, and clearing touches no device, so it stays clickable even
        # while the label reads `List sent, unplug Edge` - the manual twin of
        # the unplug reset, no confirmation asked
        self.clear_button = ttk.Button(buttons, text="Clear",
                                       command=self.reset_session)
        self.clear_button.pack(side="left", padx=4, pady=4)
        self.link = ttk.Label(buttons)
        self.set_link(LINK_OFF)
        self.link.pack(side="right", padx=8, pady=4)

        self.status = ttk.Label(root, text="no rows yet: read from the Edge or "
                                "import a cache list", anchor="w")
        self.status.pack(side="bottom", fill="x")
        self.render_table()
        self.start_big(root)

    def start_big(self, root) -> None:
        """Start the window at one and a half times its content width and twice
        its content height.

        Measured after the first render: the tree's requested width is the sum
        of the widths ``fit_columns`` just gave the columns, so the multipliers
        leave the table roomy instead of squeezed - the width gets only 1.5 of
        them, because three times a wide table on a wide screen is more than the
        eye wants to cross, and the height gets only 2 for the same reason: three
        times the few rows this window usually holds is mostly empty
        ``-fieldbackground``. Clamped to the screen.
        """

        root.update_idletasks()
        root.geometry("{}x{}".format(
            min(int(1.5 * root.winfo_reqwidth()), root.winfo_screenwidth()),
            min(2 * root.winfo_reqheight(), root.winfo_screenheight())))

    def render_table(self):
        """Redraw the table from the rows: the box, the colours, the counts."""

        self.tree.delete(*self.tree.get_children())
        for index, row in enumerate(self.c.table.rows):
            self.tree.insert("", "end", iid=f"r{index}",
                             values=row.values, tags=(row.state,))
        self.fit_columns()
        self.status["text"] = (f"{self.c.prompt()}  |  {len(self.c.table.rows)} "
                              f"row(s)")

    def fit_columns(self):
        """Give every column the width of the widest string in it, then spread
        the tree's slack over the columns so the headings span the window.

        The tk Treeview has no autosize: it takes the widths it is given and
        squeezes the columns when the window is smaller than that, which is how
        this table became unreadable. Measuring the rows with the tree's own
        font and setting the widths again is what makes the window wide enough
        instead, so nothing is ever cut and no column is guesswork. Growing
        follows the same rule one way only: a column is never narrower than its
        widest cell, and when the tree is wider than the content asks for, the
        leftover is handed out in proportion to the natural widths - the table
        then ends where the window ends instead of leaving a band of
        ``-fieldbackground`` to the right of the headings.
        """

        rows = [row.values for row in self.c.table.rows]
        wanted = []
        for index, (column, heading, _anchor) in enumerate(self.columns):
            widest = self.font.measure(heading)
            for values in rows:
                widest = max(widest, self.font.measure(values[index]))
            wanted.append(widest + COLUMN_PAD)
        total = sum(wanted)
        free = self.tree.winfo_width() - COLUMN_PAD
        if total < free:
            # an unmapped tree is 1 px wide: then the natural widths stand, and
            # the <Configure> binding below re-runs this once the window has
            # the size start_big asked for
            spare = free - total
            share = 0
            for index, width in enumerate(wanted):
                grow = spare * width // total
                wanted[index] += grow
                share += grow
            wanted[wanted.index(max(wanted))] += spare - share
        for width, (column, _heading, _anchor) in zip(wanted, self.columns):
            self.tree.column(column, width=width)

    def on_click(self, event):
        """Toggle the row's box when the click lands in the box column.

        The row under the cursor keeps its own colour because the tree was
        built ``selectmode="none"`` - see the note where the tree is created.
        """

        if self.posted and self.row_menu.winfo_viewable():
            # a menu is on screen, so a click anywhere else on the window
            # belongs to that menu, not to a row: it closes the menu and
            # changes no box, which is the safe direction for both
            self.close_menu()
            self.report("menu closed: nothing saved")
            return
        row_id = self.tree.identify_row(event.y)
        if not row_id or self.tree.identify_column(event.x) != "#1":
            return
        index = int(row_id[1:])
        line = self.c.toggle(index)
        self.render_table()
        # the toggle line already carries the counts, so it needs no suffix
        self.report(line)

    def on_right_release(self, event):
        """The right button came up over a row: post the menu, leave it up.

        Two measurements on this Tk (8.6) decide the shape here:

        * ``tk_popup`` is a method of ``Menu`` and of no widget, so the
          widget route this replaces raised ``AttributeError`` - which Tk
          writes to a terminal only - and no menu appeared at all;
        * posting on the **press** made the menu live only while the button
          was held down: Tk's own menu bindings (`menu.tcl`:
          ``bind Menu <ButtonRelease> {tk::MenuInvoke %W 1}``) unpost a menu
          that was posted outside Tk's popup route as soon as any button
          comes up over it, so the menu vanished at the release and could
          not be clicked, which is what was reported back.

        So the menu is posted where Windows and KDE show one - on the
        release - and then stays until something closes it. ``post`` takes
        **screen** coordinates: measured with the window at +300+200,
        ``post(50,50)`` puts the menu at screen 50,50, and
        ``winfo_containing(50,50)`` reads that menu while (350,250) reads
        the treeview, which is the point an event's ``x_root``/``y_root``
        carry. The row is remembered rather than selected: the tree was
        built ``selectmode="none"`` so no click paints a row, and this
        action must not change what the table means.
        """

        row_id = self.tree.identify_row(event.y)
        self.close_menu()
        if not row_id:
            # a right click over the empty space below the rows, or over a
            # scrollbar: there is no row to offer a menu for, and the line
            # says so instead of the window looking dead
            self.report("no saved location under the click")
            return
        self.picked = int(row_id[1:])
        self.row_menu.entryconfig(
            0, state="normal" if self.c.table.rows[self.picked].device
            else "disabled")
        self.row_menu.post(event.x_root, event.y_root)
        self.posted = True

    def on_menu_release(self, event):
        """A left or middle click on the menu that is up: that is the pick.

        The menu holds exactly one entry, so where in it the button came up
        does not matter, and a click that lands outside it never reaches
        this handler at all - it goes to the widget under the cursor, and
        :meth:`on_click` closes the menu there. Tk's own menu bindings may
        invoke the entry too, once Tk has activated it (which happens when
        the pointer moves over the posted menu), and both routes end in
        :meth:`save_gpx`, which clears ``self.picked`` the moment it acts,
        so one row can never be saved twice.
        """

        if not (self.posted and self.row_menu.winfo_viewable()):
            return
        self.posted = False
        self.row_menu.unpost()
        self.save_gpx()

    def close_menu(self, event=None):
        """Take the menu off the screen and forget the row it was posted for.

        Also the **Escape** handler: Tk unposts the menu itself there, so
        all this has to do is drop the two pieces of state that say a pick
        is waiting, and unposting twice costs nothing.
        """

        self.posted = False
        self.picked = None
        self.row_menu.unpost()

    def save_gpx(self):
        """**Save this row as .gpx**: a save dialog asks where the file goes.

        Asked every time by decision - there is no fixed export folder, so a
        store never needs explaining - and the dialog is a **save** dialog
        with this app's own file name already typed in: one click accepts it,
        typing over it stays free, and the point of the dialog is that the
        user names the file as they choose where it goes. No confirmation
        follows: writing a file where the user just pointed is the asked-for
        action, and an existing file of that name is replaced by decision,
        so the status line says which of the two happened and names the
        file it wrote. The dialog starts in the folder the last file of
        **this run** went to (see :attr:`Controller.last_export_dir`): a
        remembered folder is one click saved on every next export, and
        **Clear** or an unplug forgets it with the table, because that
        attribute lives on the object those actions replace.
        """

        index, self.picked = self.picked, None
        if index is None:
            return
        reason = self.c.gpx_missing(index)
        if reason:
            # asked before the save dialog: a greyed item cannot be picked
            # by Tk, but this app reads the pick itself (see
            # :meth:`on_right_release`), so the same row has to be refused
            # here too - and refusing it before the dialog is the point
            self.report(f"not saved: {reason}")
            return
        path = picker.save_as("Save this saved location (.gpx)",
                              self.c.gpx_suggestion(index),
                              self.c.last_export_dir)
        if not path:
            self.report("not saved: no file chosen")
            return
        try:
            written, replaced = self.c.save_gpx(index, path)
        except (sync.SyncError, OSError) as error:
            self.report(f"not saved: {error}")
            return
        # remembered only now: the next save dialog starts in the folder that
        # worked, and a cancelled or failed one leaves that memory alone
        self.c.last_export_dir = os.path.dirname(written)
        self.report(f"saved {written}"
                    + (" | replaced a file that was already there"
                       if replaced else ""))

    def set_link(self, text: str) -> None:
        """Put one of the four texts on the label, with its colour."""

        self.link.configure(text=text,
                            style=theme.LINK_STYLES[LINK_STYLE[text]])

    def set_connecting(self) -> None:
        """The read is on its way: the label says so, the buttons stay put.

        tkinter freezes for the length of an MTP session (one session per
        button press, no threads - see ``AGENTS.md``), so this is the state the
        window is in while the unit is being read, and ``read_device`` repaints
        before the session opens, otherwise the word would arrive too late.
        """

        self.set_link(LINK_READING)
        self.root.update_idletasks()

    def set_connected(self, connected: bool) -> None:
        """Hand over the three greyed-out buttons, or take them back.

        Connected means this session has read the unit: the MTP session itself
        closes with the action that opened it, so the label describes the state
        the window holds, not a live connection.
        """

        self.set_link(LINK_ON if connected else LINK_OFF)
        for button in self.gated:
            button.state(["!disabled"] if connected else ["disabled"])

    def set_sent(self) -> None:
        """A file is on its way to the unit: nothing else may run now.

        Every button goes grey, the read button with them - reading the unit
        again before its boot has indexed the sent file is the replug hazard
        measured in ``AGENTS.md``, and by decision the run ends there: the user
        unplugs and finishes. ``watch_unplug`` is what notices the cable went
        empty, and the window then forgets everything it knew.
        """

        self.set_link(LINK_SENT)
        for button in self.buttons:
            button.state(["disabled"])
        self.sent = True
        self.watch_unplug()

    def watch_unplug(self) -> None:
        """The sent state waits for the Edge to leave the bus, then resets.

        The only timer in this app, and it exists only between a send and the
        unplug: once a second the bus is enumerated by ``edge_on_bus``, which
        opens no device and lists nothing - the crash measured in ``AGENTS.md``
        came from the open and the listing that followed an open, never from
        the enumeration ``connect`` starts with. It stops on its own as soon as
        the Edge is gone: nothing here reconnects or re-reads the unit.
        """

        self.root.after(UNPLUG_POLL_MS, self.check_bus)

    def check_bus(self) -> None:
        """One enumeration: still there, wait another second; gone, forget it."""

        if not self.sent:
            return
        try:
            present = edge_on_bus()
        except DeviceError as error:
            # a bus check that fails says nothing about the cable, so no reset
            # on a guess: watching stops and the line says why
            self.report(f"unplug not detected: {error}")
            return
        if present:
            self.root.after(UNPLUG_POLL_MS, self.check_bus)
            return
        self.reset_session("device unplugged: table cleared, read from the "
                           "Edge again")

    def reset_session(self, line: str = "cleared: table empty, read from the "
                      "Edge again") -> None:
        """Forget the session: the manual Clear, and what the unplug poll ends in.

        A new ``Controller`` is the point - its table, the device name, the
        inbox listing and any prepared file go, so the next read cannot concat
        itself onto what this session remembered. The label returns to
        ``LINK_OFF`` with the three gated buttons grey and the read button
        live, which is exactly the gate a restart shows; Clear itself is never
        greyed, so this is reachable from any state, the sent one included,
        where it also stops the poll below. Nothing on the unit or in the backup
        store is touched: this is the window forgetting, nothing more.
        """

        self.sent = False  # check_bus stops re-arming: the reset cancels the poll
        self.c = Controller()
        self.render_table()
        self.set_connected(False)
        self.read_button.state(["!disabled"])
        self.report(line)

    def report(self, text: str) -> None:
        """Write the one status line: the last thing that happened.

        Whitespace is collapsed, so a report that arrives on several lines
        lands as one: the debug box that used to keep a log of these is gone.
        """

        self.status["text"] = " ".join(text.split())

    # --- inputs ---------------------------------------------------------

    def pick_list(self):
        """**Import List**: one dialog, any number of ``.loc`` and ``.gpx`` files.

        The filter offers both extensions and the dialog takes several files at
        once, so a pocket query and a single cache download are picked together
        and land in the table in the order the tool returned them; pressing the
        button again adds more files to the same table.
        """

        paths = picker.open_files(
            "Import List (.gpx or .loc)",
            [("cache list", ("*.gpx", "*.loc"))])
        if not paths:
            return
        try:
            line = self.c.load_cache_lists(paths)
        except (ListError, OSError) as error:
            self.render_table()
            self.report(f"list not imported: {error}")
            return
        self.render_table()
        self.report(line)

    def read_device(self):
        self.set_connecting()
        try:
            line = self.c.read_device()
        except (sync.SyncError, FitError, DeviceError) as error:
            # the download and its parse are one action: a file that does not
            # add up is reported on the status line, not raised into the
            # terminal, and the run stops there
            self.set_connected(False)
            self.report(f"device not read: {error}")
            return
        self.set_connected(True)
        self.render_table()
        self.report(line)

    # --- apply ----------------------------------------------------------

    def apply(self):
        """Build and check the file, show the counts, then delete and push."""

        try:
            path = self.c.prepare()
        except (sync.SyncError, FitError) as error:
            self.report(f"apply refused: {error}")
            return
        if self.c.inbox_holds_saved_locations():
            if not picker.ask_yes_no(
                    "Inbox not empty",
                    "GARMIN/NewFiles already holds a Locations.fit that has "
                    "not been absorbed yet. Delete it first? Nothing on the "
                    "device is touched until you say yes."):
                self.report("not applied: the inbox still holds its own file")
                return
            self.report(self.c.clear_inbox())
        # the confirmation stays one sentence: the table above already shows
        # which rows are red, and the route the delete-then-push takes is
        # written up in doc/how-it-works.md, not in this window.
        if not picker.ask_yes_no("Apply this table to the Edge?",
                                 self.c.prompt()):
            self.report("not applied: confirmation declined")
            return
        try:
            self.report(f"prepared locally: {path}")
            self.report(self.c.apply())
        except (sync.SyncError, DeviceError, FitError) as error:
            # a refusal is the table's; a failure came after the unit's file
            # was deleted, so the line says which: the message itself names the
            # backup to send back, and the bytes that were offered stay on disk
            self.report(f"apply failed: {error}")
            return
        self.set_sent()

    def restore_backup(self):
        """Pick one stored file, confirm, then send it back to the unit.

        The picker opens in the backup store, so the stored names are not
        recited first: one status line says when there is nothing to restore.
        """

        if not backups.listing():
            self.report("nothing to restore: Apply keeps the file the unit "
                        "held before it, the newest 10 of them")
            return
        path = picker.open_file("Restore backup (.fit)",
                                [("saved locations", "*.fit")],
                                start_dir=backups.directory())
        if not path:
            return
        try:
            file = self.c.read_backup(path)
        except sync.SyncError as error:
            self.report(f"backup refused: {error}")
            return
        if not picker.ask_yes_no(
                "Restore this backup on the Edge?",
                f"Write these {len(file.records)} saved locations to the Edge?"):
            self.report("not restored: confirmation declined")
            return
        try:
            self.report(self.c.restore(path))
        except (sync.SyncError, DeviceError, FitError) as error:
            self.report(f"restore refused: {error}")
            return
        self.set_sent()


def main(cache_lists=None):
    """Launch the window, with the files named on the command line loaded first.

    Several are allowed, in either format. The command line loads a table, it
    does not bypass a gate: the read-first rule still greys Apply until this
    session has read the Edge.
    """

    controller = Controller()
    note = ""
    if cache_lists:
        try:
            note = controller.load_cache_lists(cache_lists)
        except ListError as error:
            note = str(error)
    # Names the X window after the launcher file: Tk 8.6 has no ``wm class``
    # subcommand (measured: its list runs iconbitmap..iconwindow), so
    # baseName/className here are the only route, and the desktop matches a
    # window to ``share/applications/edge-caching.desktop`` by that name.
    # Not checkable under Xvfb, where Tk maps no X window at all (measured:
    # xwininfo gives the root window 0 children); this Tk capitalizes the class
    # to ``Edge-caching``, seen through ``winfo_class()``.
    root = tk.Tk(baseName="edge-caching", className="edge-caching")
    app = App(root, controller)
    if note:
        app.report(note)
    root.mainloop()

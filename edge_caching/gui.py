"""The GUI: tkinter, a **table** of saved locations plus a small debug box.

The table is the plan: one row per geocache code (and one per foreign device
record), a box per row, and three colours - blue stays, green goes in as new,
red is deleted or withheld. Every device mutation is still gated: nothing writes
until the table has been looked at and the user has said yes.

Why the shape is this way (measured facts and decisions, see ``AGENTS.md``):

* Presence in a loaded ``.loc`` file decides nothing on its own: a device row
  survives unless its box is unchecked, so an accidentally short list cannot
  delete saved locations. Unchecking a row only a list holds keeps it out of the
  file - one column, one click, both directions.
* The write goes to the inbox ``GARMIN/NewFiles/Locations.fit`` after the unit's
  ``GARMIN/Locations/Locations.fit`` object is deleted and the delete verified:
  measured on this Edge, the inbox file **merges**, so without the delete a
  red row would survive. The device absorbs the inbox file at its next boot,
  so the run ends with an instruction to unplug.
* The device is only connected on an explicit action. A process that connected
  and listed the unit straight after a replug crashed the Edge, so nothing here
  auto-connects, watches, or re-reads on a timer; a session is synchronous and
  the freeze it causes is accepted.
* A KDE MTP service holding the device is reported with an instruction. This app
  never stops it and never closes the user's file manager.
* Before Apply replaces the device's file, that file is copied to the app's
  backup store (at most 10 kept), and **Restore backup** sends one back over the
  same delete-then-push route. The store is the rollback: verified on the unit,
  a delete plus an inbox push left exactly the new list on the screen.
* After the push the run ends: the file was rendered, re-parsed and CRC-checked
  before it was sent, and the delete was verified in the same session. Nothing
  here re-reads the unit to confirm the boot took the file.
"""

from __future__ import annotations

import os
import tempfile

import tkinter as tk
from tkinter import ttk
from tkinter import font as tkfont
from tkinter import filedialog, messagebox, scrolledtext

from . import backups, sync
from .device import Device, DeviceError
from .fit import FitError, LocationsFile
from .loc import LocError

DEVICE_FILE = "Locations.fit"
DEVICE_FOLDER = ("Garmin", "Locations")
INBOX_FOLDER = ("Garmin", "NewFiles")

#: Slack added to a measured column width: cell padding, plus the difference
#: between the tk default font and whatever the ttk theme draws the cells in.
COLUMN_PAD = 14

# The route the Apply gate takes, in the user's words. It goes in the debug
# box, not in the confirmation prompt: decided this round that the prompt is
# one line, the sentence about what will be deleted, kept and added.
APPLY_ROUTE = (
    "This deletes GARMIN/Locations/Locations.fit on the Edge, then sends the "
    "table's file to GARMIN/NewFiles/Locations.fit - measured on this unit the "
    "inbox file merges, so the delete is what makes a red row disappear, and "
    "that delete is checked before anything is sent. The file the unit holds "
    "now is copied to the backup store first. Unplug the Edge afterwards: that "
    "is when the device indexes the file.")
RESTORE_ROUTE = (
    "This deletes GARMIN/Locations/Locations.fit on the Edge and sends that "
    "stored file in its place: a backup is a whole file, so a previous set of "
    "saved locations comes back whole, never as an undo. What is on the unit "
    "now is copied to the backup store first, and the Edge needs an unplug "
    "afterwards. The table in this window is not involved.")


class Controller:
    """Session state, no tkinter: the table, what Apply does, nothing else."""

    def __init__(self):
        self.table = sync.Table()
        self.device_name = None
        self.device_path = None  # where this session's device dump landed
        self.inbox = []          # what the inbox holds, as last listed
        self.pending = None      # (LocationsFile, local path) awaiting Apply
        self.backup = None       # stored copy of the device file, once taken

    # --- the table --------------------------------------------------------

    def load_cache_list(self, path):
        """Append one ``.loc`` list to the table. Repeatable: lists accumulate,
        and a code in two files takes the later one's values."""

        line = self.table.add_list(path)
        self.pending = None
        return line

    def set_device(self, file: LocationsFile):
        """Rows for a device file this session read. Nothing is written."""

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

    def removed(self) -> list:
        """What this run deletes, named, for the confirmation prompt."""

        return [f"{row.key} {row.label}" for row in self.table.removed()]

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
            handle, path = tempfile.mkstemp(suffix=".fit", prefix="Locations-")
            os.close(handle)
            device.get_file(wanted[0]["item_id"], path)
        finally:
            device.close()
        self.device_path = path
        summary = self.set_device(LocationsFile.read(path))
        inbox_note = (
            "inbox " + "/".join(INBOX_FOLDER) + " is empty"
            if not self.inbox else
            "inbox holds: " + ", ".join(
                f"{k['name']} ({k['filesize']} bytes)" for k in self.inbox))
        return (f"{summary} | folder {locations['item_id']} object "
                f"{wanted[0]['item_id']} | {inbox_note}")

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
                "the unit holds, so no session opens on the device")
        handle, path = tempfile.mkstemp(suffix=".fit", prefix="Locations-out-")
        os.close(handle)
        result.save(path)
        self.pending = (result, path)
        return path, result.describe()

    @property
    def device_file(self) -> LocationsFile | None:
        return self.table.device_file

    # --- apply ------------------------------------------------------------

    def apply(self):
        """Delete the device's saved-locations file, then send the new one.

        The route measured on the unit (``AGENTS.md``): the inbox file **merges**,
        so a rewrite cannot drop a record, and the object in
        ``GARMIN/Locations`` deletes cleanly - the folder then holds nothing,
        which :meth:`Device.delete_file` verifies before anything is pushed,
        because had it quietly failed the push would have merged into the records
        that were meant to go away. Both steps run in one session.

        The file the unit held before this run is copied to the backup store
        first, and nothing here re-reads the unit afterwards.
        """

        if self.pending is None:
            raise sync.SyncError("nothing prepared: change the table and prepare "
                                 "first")
        path = self.pending[1]
        self.backup = self.backup_device_file()
        device = Device.connect()
        try:
            locations = device.resolve_folder(*DEVICE_FOLDER,
                                              items=device.listing())
            removed = device.delete_file(locations, DEVICE_FILE)
            # ids shift when objects go away, so the inbox is resolved again
            inbox = device.resolve_folder(*INBOX_FOLDER, items=device.listing())
            device.send_file(path, inbox["item_id"], inbox["storage_id"],
                             DEVICE_FILE)
            # the listing above predates the send: re-read it, so the pane
            # reports the object that is really on the unit now
            self.inbox = device.children_of(inbox["item_id"], device.listing())
        finally:
            device.close()
        removed_note = ("deleted object(s) " + ", ".join(map(str, removed))
                        if removed else "nothing to delete on the unit")
        kept_note = (
            f"the file that was on the unit is kept as {self.backup.name}"
            if self.backup else
            "no backup was taken: this session read no device file")
        return (
            f"{removed_note}; sent {os.path.getsize(path)} bytes as "
            f"{'/'.join(INBOX_FOLDER)}/{DEVICE_FILE}. {kept_note}. The device "
            "indexes files only at boot: unplug the Edge and plug it back in - "
            "that is where this run ends.")

    def backup_device_file(self):
        """Copy the file this session read from the unit into the backup store.

        This is the whole file that would have to be re-sent to undo the run:
        the inbox merges, so a previous set of saved locations comes back only
        as another delete-then-push. The store keeps the newest 10 (see
        :mod:`edge_caching.backups`).
        """

        if self.device_path is None or self.device_file is None:
            return None
        return backups.keep(self.device_path, len(self.device_file.records))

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

        file = self.read_backup(path)
        self.backup = self.backup_device_file()
        device = Device.connect()
        try:
            locations = device.resolve_folder(*DEVICE_FOLDER,
                                              items=device.listing())
            removed = device.delete_file(locations, DEVICE_FILE)
            inbox = device.resolve_folder(*INBOX_FOLDER,
                                          items=device.listing())
            device.send_file(path, inbox["item_id"], inbox["storage_id"],
                             DEVICE_FILE)
            self.inbox = device.children_of(inbox["item_id"],
                                            device.listing())
        finally:
            device.close()
        self.pending = None
        kept_note = (
            f"the state before this restore is kept as {self.backup.name}"
            if self.backup else
            "no backup of the state on the unit: this session read no device file")
        return (
            f"{len(file.records)} saved locations sent as "
            f"{'/'.join(INBOX_FOLDER)}/{DEVICE_FILE} (deleted object(s) "
            f"{', '.join(map(str, removed)) or 'none'}). {kept_note}. "
            "Unplug the Edge and plug it back in: that is when the device "
            "takes the file.")


class App:
    """The tkinter shell: the table, a small debug box under it, the buttons."""

    def __init__(self, root, controller=None):
        self.c = controller or Controller()
        self.root = root
        root.title("Edge Caching")

        # --- the table: one row per code, a box, three colours ----------
        # column id, heading, text anchor. Widths are measured per render
        # (see :meth:`fit_columns`): the tk Treeview has no autosize, and the
        # fixed widths this table used to carry made every column unreadable.
        self.columns = (("mark", "Keep", "center"), ("code", "Code", "w"),
                        ("name", "Cache name", "w"), ("lat", "Lat", "w"),
                        ("lon", "Lon", "w"), ("source", "From", "w"))
        frame = tk.Frame(root)
        frame.pack(side="top", fill="both", expand=True)
        self.tree = ttk.Treeview(frame, columns=[c for c, _, _ in self.columns],
                                show="headings")
        self.font = tkfont.nametofont("TkDefaultFont")
        for column, heading, anchor in self.columns:
            self.tree.heading(column, text=heading)
            self.tree.column(column, stretch=False, anchor=anchor)
        self.tree.tag_configure("stay", foreground="#1035c4")   # blue
        self.tree.tag_configure("new", foreground="#0a6b12")    # green
        self.tree.tag_configure("out", foreground="#b30000")    # red
        bar = ttk.Scrollbar(frame, orient="vertical",
                            command=self.tree.yview)
        self.tree.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)
        # the box column only: a click elsewhere on a row does nothing
        self.tree.bind("<Button-1>", self.on_click)

        # --- the debug box: reports, never the plan ---------------------
        self.pane = scrolledtext.ScrolledText(root, wrap="word", height=8,
                                              width=90)
        self.pane.pack(side="bottom", fill="x")

        buttons = tk.Frame(root)
        buttons.pack(side="bottom", fill="x")
        self.button = {}
        for text, command in (
            ("Cache list", self.pick_list),
            ("Read device", self.read_device),
            ("Apply", self.apply),
            ("Restore backup", self.restore_backup),
        ):
            widget = tk.Button(buttons, text=text, command=command)
            widget.pack(side="left", padx=4, pady=4)
            self.button[text] = widget

        self.status = tk.Label(root, text="no rows yet: read the device or "
                               "load a cache list", anchor="w")
        self.status.pack(side="bottom", fill="x")
        self.render_table()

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
        """Give every column the width of the widest string in it.

        The tk Treeview has no autosize: it takes the widths it is given and
        squeezes the columns when the window is smaller than that, which is how
        this table became unreadable. Measuring the rows with the tree's own
        font and setting the widths again is what makes the window wide enough
        instead, so nothing is ever cut and no column is guesswork.
        """

        rows = [row.values for row in self.c.table.rows]
        for index, (column, heading, _anchor) in enumerate(self.columns):
            widest = self.font.measure(heading)
            for values in rows:
                widest = max(widest, self.font.measure(values[index]))
            self.tree.column(column, width=widest + COLUMN_PAD)

    def on_click(self, event):
        """Toggle the row's box when the click lands in the box column."""

        row_id = self.tree.identify_row(event.y)
        if not row_id or self.tree.identify_column(event.x) != "#1":
            return
        index = int(row_id[1:])
        line = self.c.toggle(index)
        self.render_table()
        # the toggle line already carries the counts, so it needs no suffix
        self.status["text"] = line

    def show(self, text, status=None):
        self.pane.insert("end", text.rstrip() + "\n\n")
        self.pane.see("end")
        if status is not None:
            self.status["text"] = status

    # --- inputs ---------------------------------------------------------

    def pick_list(self):
        path = filedialog.askopenfilename(
            title="Cache list (.loc)", filetypes=[("cache list", "*.loc")])
        if not path:
            return
        try:
            self.show(self.c.load_cache_list(path), status="cache list loaded")
        except LocError as error:
            self.show(str(error), status="cache list not read")
        self.render_table()

    def read_device(self):
        try:
            summary = self.c.read_device()
        except DeviceError as error:
            self.show(str(error), status="device not read")
            return
        self.show(f"device: {self.c.device_name}\n{summary}",
                  status="device read")
        self.render_table()

    # --- apply ----------------------------------------------------------

    def apply(self):
        """Build and check the file, show the counts, then delete and push."""

        try:
            path, summary = self.c.prepare()
        except (sync.SyncError, FitError) as error:
            self.show(str(error), status="nothing to apply")
            return
        if self.c.inbox_holds_saved_locations():
            if not messagebox.askyesno(
                    "Inbox not empty",
                    "GARMIN/NewFiles already holds a Locations.fit that has "
                    "not been absorbed yet. Delete it first? Nothing on the "
                    "device is touched until you say yes."):
                self.show("left alone: the inbox still holds its own file",
                          status="not applied")
                return
            self.show(self.c.clear_inbox(), status="inbox cleared")
        # the counts and the row list go to the debug box, not into the
        # prompt: decided this round that the confirmation is one sentence,
        # and the table above already shows which rows are red.
        self.show("\n".join([self.c.table.describe(), APPLY_ROUTE]))
        if not messagebox.askyesno("Apply this table to the Edge?",
                                   self.c.prompt(), parent=self.root):
            self.show("not applied: confirmation declined", status="not applied")
            return
        try:
            self.show(f"prepared locally: {path}\n{summary}")
            self.show(self.c.apply(), status="sent, unplug to re-index")
        except (sync.SyncError, DeviceError, FitError) as error:
            self.show(str(error), status="apply refused")
            return
        self.show(
            "Rows show their code as the Name and the cache name as Comments, "
            "both measured on the unit. Anything you unchecked can come back "
            "through the Restore backup button.")

    def backups_shown(self):
        """Name the stored backups so the picker is not a guess."""

        stored = backups.listing()
        if not stored:
            self.show("no backups yet: Apply keeps the file the unit held "
                      "before it, the newest 10 of them",
                      status="nothing to restore")
            return stored
        self.show("backups on this machine, newest first:\n"
                  + "\n".join(f"  {path.name}" for path in stored))
        return stored

    def restore_backup(self):
        """Pick one stored file, confirm, then send it back to the unit."""

        stored = self.backups_shown()
        if not stored:
            return
        path = filedialog.askopenfilename(
            title="Restore backup - pick a file",
            initialdir=str(backups.directory()),
            filetypes=[("saved locations", "*.fit")])
        if not path:
            return
        try:
            file = self.c.read_backup(path)
        except sync.SyncError as error:
            self.show(str(error), status="backup refused")
            return
        self.show(f"{os.path.basename(path)}: {file.describe()}\n{RESTORE_ROUTE}")
        if not messagebox.askyesno(
                "Restore this backup on the Edge?",
                f"Write these {len(file.records)} saved locations to the Edge?",
                parent=self.root):
            self.show("not restored: confirmation declined",
                      status="not restored")
            return
        try:
            self.show(self.c.restore(path), status="sent, unplug to re-index")
        except (sync.SyncError, DeviceError, FitError) as error:
            self.show(str(error), status="restore refused")
            return


def main(cache_list=None):
    """Launch the pane, with one cache list loaded into the table when given."""

    controller = Controller()
    notes = []
    if cache_list:
        try:
            notes.append(controller.load_cache_list(cache_list))
        except LocError as error:
            notes.append(str(error))
    root = tk.Tk()
    app = App(root, controller)
    if notes:
        app.show("\n".join(notes))
    root.mainloop()

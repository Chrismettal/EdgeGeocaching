"""Picking files and answering yes/no with the desktop's own dialog tool.

Why not Tk's own dialog: it is drawn by the tk toolkit, so it keeps the look
of tk and stays light on a desktop that is not tk at all. Every desktop ships
a command-line dialog tool instead, and the script convention is to use
whichever one is installed: ``kdialog`` (KDE), ``zenity`` (GNOME), ``yad``
(XFCE). There is no cross-desktop picker to call - ``xdg-open`` and ``gio
open`` open things *in* desktop apps and never print a path, and .NET's
``OpenFileDialog`` is Windows-only - so the chain below is what "the system
file picker" means in practice. Measured on this host: ``kdialog`` 26.12.0
(``/usr/bin/kdialog``) and ``zenity`` 4.2.2 are both installed, ``yad`` is
not, and the KDE file manager's own CLI offers only ``--select``, ``--split``,
``--new-window``, ``--admin`` and ``--daemon``: it can show you a folder but
cannot hand back what was chosen, which is why Dolphin is not the picker.

Cancel is never an error: a cancelled dialog reads as "nothing was picked"
and the run stops there, with nothing sent to the device. A tool that does
not understand the option it was handed is a different thing: it exits
non-zero **immediately**, with its complaint on stderr and no dialog on
screen, which would otherwise read as a cancel the user never made - see
why the export used to report a refused folder pick without asking
anyone anything. So each route checks the option against the tool's own
help first and falls through to the next tool when it is not there.

Picking several files at once is available on both tools - kdialog's
``--multiple`` with ``--separate-output``, zenity's ``--multiple`` with
``--separator`` (a pipe by default) - and that is the route the **Import
List** button takes, so a pocket query, a ``.loc`` list and a single cache
download can be chosen in one dialog. Writing **one file** is the other
side of it, and the dialog is a **save** dialog: kdialog's
``--getsavefilename [start] [filter]`` and zenity's ``--file-selection
--save`` with ``--filename=`` both start from a path that carries the name
to pre-fill, which is what the per-row ``.gpx`` export opens. A folder
chooser was the earlier shape of that export and is gone by decision:
the user names the file while choosing where it goes, so the suggested
``<code> - <cache name>.gpx`` sits in the dialog ready to be accepted or
typed over.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from functools import lru_cache

KDIALOG = "kdialog"
ZENITY = "zenity"

#: What zenity puts between the paths of one multi-file pick. Its own default
#: is a pipe, so it is set here to a newline, the only separator that cannot
#: collide with a path (see the zenity file-selection notes below).
SEPARATOR = "\n"

#: The one type this app writes out, offered as the save dialog's filter:
#: kdialog prints such a filter as ``GPX file(*.gpx)``, which is why the
#: label carries no parentheses of its own.
GPX_FILETYPES = (("GPX file", "*.gpx"),)


@lru_cache(maxsize=None)
def _help_text(tool: str, group: str) -> str:
    """What one desktop tool says its own options are.

    Asked of the tool itself, never assumed: the option set moves between
    versions of the same tool, and a name that is gone from it makes the tool
    exit straight away with a complaint on stderr, which the callers below
    would otherwise read as "the user cancelled". ``zenity`` prints its
    file-selection options under ``--help-file-selection`` - the top-level
    help omits ``--directory``, which is why ``group`` exists - and
    ``kdialog`` prints everything in one ``--help``.
    """

    cmd = [tool, f"--help-{group}"] if group else [tool, "--help"]
    done = subprocess.run(cmd, capture_output=True, text=True,
                          errors="replace")
    return done.stdout + done.stderr


def _supports(tool: str, option: str, group: str = "") -> bool:
    """Whether that tool carries this option in the help it prints itself."""

    return f"--{option}" in _help_text(tool, group)


def _pick_tool(kdialog_option: str, zenity_option: str,
               zenity_group: str = "file-selection") -> str:
    """The dialog tool to ask with: KDE, else GNOME, else an empty string.

    An empty string means neither tool can carry this dialog, and the caller
    falls back to tkinter's own. The check is the whole point: the chain's
    order says KDE first, and the option check says whether KDE's tool
    can draw *this* dialog on this machine right now.
    """

    if shutil.which(KDIALOG) and _supports(KDIALOG, kdialog_option):
        return KDIALOG
    if shutil.which(ZENITY) and _supports(ZENITY, zenity_option, zenity_group):
        return ZENITY
    return ""


def _patterns(pattern) -> str:
    """One file-type entry's patterns as one string: ``*.loc`` or a tuple."""

    return pattern if isinstance(pattern, str) else " ".join(pattern)


def argv_getopenfilename(title, filetypes, start_dir=None):
    """One existing file, KDE's way: start directory then filter.

    ``filetypes`` is the tk list of ``(label, pattern)`` pairs; KDE's filter
    repeats it as ``label(*.loc)``, which is the form kdialog's own manual page
    shows.
    """

    filters = " ".join(f"{label}({_patterns(pattern)})"
                       for label, pattern in filetypes)
    cmd = [KDIALOG, "--title", title, "--getopenfilename",
           str(start_dir or ".")]
    return cmd + [filters] if filters else cmd


def argv_getopenfilenames(title, filetypes, start_dir=None):
    """Several existing files, KDE's way.

    Read off kdialog's own compatibility table (``src/dialog-compat.txt`` in
    its source): ``--multiple`` lets ``--getopenfilename`` return several files
    and ``--separate-output`` prints each on its own line, which is the form
    this app splits. ``kdialog`` is not installed on the development host, so
    this route is documented rather than measured - see ``AGENTS.md``.
    """

    filters = " ".join(f"{label}({_patterns(pattern)})"
                       for label, pattern in filetypes)
    cmd = [KDIALOG, "--title", title, "--multiple", "--separate-output",
           "--getopenfilename", str(start_dir or ".")]
    return cmd + [filters] if filters else cmd


def argv_yes_no(title, text):
    """Yes/no, KDE's way: exit code 0 yes, 1 no, 2 cancel."""

    return [KDIALOG, "--title", title, "--yesno", text]


def argv_file_selection(title, filetypes, multiple=False):
    """One existing file, GNOME's way; several when ``multiple`` is set.

    Measured off ``zenity --help-file-selection``: the filter is
    ``NAME | PATTERN1 PATTERN2 ...``, ``--multiple`` lets several files be
    picked and ``--separator=SEPARATOR`` sets what is printed between them -
    zenity's own default is a pipe, so a newline is asked for here - and there
    is **no start-directory option**, only ``--filename``, which suggests a
    name rather than opening a folder, so the backup store cannot be
    pre-opened when zenity is the tool in hand.
    """

    cmd = [ZENITY, "--file-selection", "--title", title]
    if multiple:
        cmd += ["--multiple", f"--separator={SEPARATOR}"]
    return cmd + [f"--file-filter={label} | {_patterns(pattern)}"
                  for label, pattern in filetypes]


def argv_question(title, text):
    """Yes/no, GNOME's way: exit code 0 yes, 1 no."""

    return [ZENITY, "--question", "--title", title, "--text", text]


def argv_getsavefilename(title, start_path, filetypes=GPX_FILETYPES):
    """Write one file, KDE's way: a save dialog starting at ``start_path``.

    Measured here on ``kdialog`` 26.12.0: its help lists
    ``--getsavefilename`` with the arguments ``[startDir] [name or mimetype
    filter]``, and that first argument may name a file - KDE's dialog then
    opens in that folder with that name waiting in its name box, which is
    how this app hands over the suggested ``<code> - <cache name>.gpx``.
    The chosen path is printed, exit 0 pick / 1 cancel.
    """

    filters = " ".join(f"{label}({_patterns(pattern)})"
                       for label, pattern in filetypes)
    cmd = [KDIALOG, "--title", title, "--getsavefilename", str(start_path)]
    return cmd + [filters] if filters else cmd


def argv_save_as(title, start_path):
    """Write one file, GNOME's way: save mode with the name set.

    Measured off this host's zenity 4.2.2 ``--help-file-selection``:
    ``--save`` is "Activate save mode" and ``--filename=FILENAME`` is
    "Set the filename" - together they are the pre-filled save dialog.
    Like the file pickers it has no start-directory option, so the folder
    travels inside that path; the chosen path is printed, exit 0 pick /
    1 cancel / 5 timeout. ``--confirm-overwrite`` sits in that same help
    as "DEPRECATED; does nothing", so no prompt of the tool's is relied
    on: this app replaces an existing file of that name by decision and
    says so on the status line.
    """

    return [ZENITY, "--file-selection", "--save", "--title", title,
            f"--filename={start_path}"]


def open_file(title, filetypes, start_dir=None):
    """Ask for one existing file: the path chosen, or "" when cancelled."""

    tool = _pick_tool("getopenfilename", "file-selection")
    if tool == KDIALOG:
        cmd = argv_getopenfilename(title, filetypes, start_dir)
    elif tool == ZENITY:
        cmd = argv_file_selection(title, filetypes)
    else:
        from tkinter import filedialog
        return filedialog.askopenfilename(
            title=title, filetypes=filetypes,
            initialdir=str(start_dir) if start_dir else None)
    done = subprocess.run(cmd, capture_output=True, text=True,
                          errors="surrogateescape")
    return done.stdout.strip() if done.returncode == 0 else ""


def open_files(title, filetypes, start_dir=None):
    """Ask for one or more existing files: every path chosen, [] when cancelled.

    The **Import List** button takes a pocket-query ``.gpx``, a ``.loc`` list
    and a single cache download in one dialog, so the pick must allow several
    files; the table accumulates, so pressing the button again adds more.
    kdialog prints its paths one per line and zenity is asked to use a newline
    as its separator; every line is stripped, and a path the app cannot open
    is refused by the loader and named on the status line, so a separator that
    did not take effect reads as one refused file, never as a silent partial
    load.
    """

    # the multi flags this route adds - ``--multiple`` and
    # ``--separate-output`` - are both in this kdialog's help (measured), and
    # zenity's ``--multiple`` is in its file-selection help, so the one
    # option checked here is the one that draws the dialog at all
    tool = _pick_tool("getopenfilename", "file-selection")
    if tool == KDIALOG:
        cmd = argv_getopenfilenames(title, filetypes, start_dir)
    elif tool == ZENITY:
        cmd = argv_file_selection(title, filetypes, multiple=True)
    else:
        from tkinter import filedialog
        picked = filedialog.askopenfilenames(
            title=title, filetypes=filetypes,
            initialdir=str(start_dir) if start_dir else None)
        return [path for path in picked if path]
    done = subprocess.run(cmd, capture_output=True, text=True,
                          errors="surrogateescape")
    return [line.strip() for line in done.stdout.splitlines()
            if line.strip()] if done.returncode == 0 else []


def save_as(title, suggested, start_dir=None):
    """Ask where to write one file: the path chosen, or "" when cancelled.

    Used by the per-row ``.gpx`` export. The dialog is a **save** dialog
    with the name already in it: the caller passes the name this app would
    use - ``<code> - <cache name>.gpx`` - and the dialog starts in
    ``start_dir`` - home when the caller names none, and home when that
    folder is not there, which covers a remembered folder
    (:attr:`Controller.last_export_dir`) someone deleted in the
    meantime - so accepting the suggestion costs one click and typing
    over it stays free. A folder chooser was the earlier shape of this
    export and is gone by decision: naming the file belongs with
    choosing where it goes. The path comes back as the tool printed it,
    stripped; a missing ``.gpx`` is added by the writer, so that rule
    has one home (see :func:`edge_caching.gpx.write_cache`).

    Which tool can draw this dialog is asked, not assumed - see
    :func:`_pick_tool`: kdialog's save option is ``--getsavefilename`` on
    this host and zenity's is ``--save``, and a tool without that option
    is passed over instead of exiting 1 and reading as a cancel the user
    never made.
    """

    start = str(start_dir) if start_dir and os.path.isdir(start_dir) else ""
    suggested = os.path.join(start or os.path.expanduser("~"),
                             os.path.basename(suggested))
    tool = _pick_tool("getsavefilename", "save")
    if tool == KDIALOG:
        cmd = argv_getsavefilename(title, suggested)
    elif tool == ZENITY:
        cmd = argv_save_as(title, suggested)
    else:
        from tkinter import filedialog
        path = filedialog.asksaveasfilename(
            title=title,
            initialdir=start or None,
            initialfile=os.path.basename(suggested),
            defaultextension=".gpx")
        return path.strip() if path else ""
    done = subprocess.run(cmd, capture_output=True, text=True,
                          errors="surrogateescape")
    return done.stdout.strip() if done.returncode == 0 else ""


def ask_yes_no(title, text):
    """One yes/no question, answered by the same tool."""

    tool = _pick_tool("yesno", "question", zenity_group="")
    if tool == KDIALOG:
        cmd = argv_yes_no(title, text)
    elif tool == ZENITY:
        cmd = argv_question(title, text)
    else:
        from tkinter import messagebox
        return messagebox.askyesno(title, text)
    return subprocess.run(cmd, capture_output=True, text=True).returncode == 0

"""Picking files and answering yes/no with the desktop's own dialog tool.

Why not Tk's own dialog: it is drawn by the tk toolkit, so it keeps the look
of tk and stays light on a desktop that is not tk at all. Every desktop ships
a command-line dialog tool instead, and the script convention is to use
whichever one is installed: ``kdialog`` (KDE), ``zenity`` (GNOME), ``yad``
(XFCE). There is no cross-desktop picker to call - ``xdg-open`` and ``gio
open`` open things *in* desktop apps and never print a path, and .NET's
``OpenFileDialog`` is Windows-only - so the chain below is what "the system
file picker" means in practice. Measured on this host: ``zenity`` 4.2.2 is
installed, ``kdialog`` and ``yad`` are not, and the KDE file manager's own
CLI offers only ``--select``, ``--split``, ``--new-window``, ``--admin`` and
``--daemon``: it can show you a folder but cannot hand back what was chosen,
which is why Dolphin is not the picker.

Cancel is never an error: a cancelled dialog reads as "nothing was picked"
and the run stops there, with nothing sent to the device.

Picking several files at once is available on both tools - kdialog's
``--multiple`` with ``--separate-output``, zenity's ``--multiple`` with
``--separator`` (a pipe by default) - and that is the route the **Import List**
button takes, so a pocket query, a ``.loc`` list and a single cache download
can be chosen in one dialog. Picking **one folder** is the other side of it:
kdialog's ``--getdir`` prints the chosen directory, and this zenity has no
``--directory-selection`` dialog of its own but does have ``--file-selection
--directory`` ("Activate directory-only selection", measured in its own help),
which is what the per-row ``.gpx`` export opens.
"""

from __future__ import annotations

import os
import shutil
import subprocess

KDIALOG = "kdialog"
ZENITY = "zenity"

#: What zenity puts between the paths of one multi-file pick. Its own default
#: is a pipe, so it is set here to a newline, the only separator that cannot
#: collide with a path (see the zenity file-selection notes below).
SEPARATOR = "\n"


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


def argv_getdir(title, start_dir=None):
    """One folder, KDE's way: the chosen directory is printed, exit 0/1."""

    return [KDIALOG, "--title", title, "--getdir",
            str(start_dir or os.path.expanduser("~"))]


def argv_directory_selection(title):
    """One folder, GNOME's way.

    Measured on this host's zenity 4.2.2: there is **no** ``--directory-
    selection`` dialog in its help, and ``--file-selection`` carries
    ``--directory``, "Activate directory-only selection" - that is the folder
    pick. Like the file pickers it has no start-directory option, prints the
    chosen path, and exits 0 pick / 1 cancel / 5 timeout.
    """

    return [ZENITY, "--file-selection", "--directory", "--title", title]


def open_file(title, filetypes, start_dir=None):
    """Ask for one existing file: the path chosen, or "" when cancelled."""

    if shutil.which(KDIALOG):
        cmd = argv_getopenfilename(title, filetypes, start_dir)
    elif shutil.which(ZENITY):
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

    if shutil.which(KDIALOG):
        cmd = argv_getopenfilenames(title, filetypes, start_dir)
    elif shutil.which(ZENITY):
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


def pick_folder(title, start_dir=None):
    """Ask for one folder: the path chosen, or "" when cancelled.

    Used by the per-row ``.gpx`` export, which is decided to ask where to write
    every time rather than keep a fixed store. kdialog starts the dialog in
    ``start_dir`` (home when the caller names none); zenity has no start
    directory, so on GNOME the dialog opens wherever zenity itself lands - the
    same asymmetry the backup picker has, see the note in
    :func:`argv_file_selection`. A trailing slash is cut: the folder is joined
    onto a file name by the caller, and the status line shows it.
    """

    if shutil.which(KDIALOG):
        cmd = argv_getdir(title, start_dir)
    elif shutil.which(ZENITY):
        cmd = argv_directory_selection(title)
    else:
        from tkinter import filedialog
        path = filedialog.askdirectory(title=title,
                                       initialdir=str(start_dir) if start_dir
                                       else None)
        return path.rstrip("/") if path else ""
    done = subprocess.run(cmd, capture_output=True, text=True,
                          errors="surrogateescape")
    path = done.stdout.strip() if done.returncode == 0 else ""
    if not path:
        return ""
    return path.rstrip("/") or "/"


def ask_yes_no(title, text):
    """One yes/no question, answered by the same tool."""

    if shutil.which(KDIALOG):
        cmd = argv_yes_no(title, text)
    elif shutil.which(ZENITY):
        cmd = argv_question(title, text)
    else:
        from tkinter import messagebox
        return messagebox.askyesno(title, text)
    return subprocess.run(cmd, capture_output=True, text=True).returncode == 0

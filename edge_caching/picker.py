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
"""

from __future__ import annotations

import shutil
import subprocess

KDIALOG = "kdialog"
ZENITY = "zenity"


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


def argv_yes_no(title, text):
    """Yes/no, KDE's way: exit code 0 yes, 1 no, 2 cancel."""

    return [KDIALOG, "--title", title, "--yesno", text]


def argv_file_selection(title, filetypes):
    """One existing file, GNOME's way.

    Measured off ``zenity --help-file-selection``: the filter is
    ``NAME | PATTERN1 PATTERN2 ...``, and there is **no start-directory
    option** - only ``--filename``, which suggests a name rather than opening
    a folder, so the backup store cannot be pre-opened when zenity is the
    tool in hand.
    """

    cmd = [ZENITY, "--file-selection", "--title", title]
    return cmd + [f"--file-filter={label} | {_patterns(pattern)}"
                  for label, pattern in filetypes]


def argv_question(title, text):
    """Yes/no, GNOME's way: exit code 0 yes, 1 no."""

    return [ZENITY, "--question", "--title", title, "--text", text]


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

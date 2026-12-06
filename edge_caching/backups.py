"""The app's own backups: the device's file as it was before each run.

Why these exist (measured facts, see ``AGENTS.md``): the inbox file **merges**,
so the only way back to a previous set of saved locations is to delete
``GARMIN/Locations/Locations.fit`` on the unit and send an older whole file
through the inbox. That makes the whole file the unit held before a run worth
keeping, which is what this store holds: at most :data:`BACKUPS` of them, oldest
dropped first, and **Restore backup** re-sends one.

Names sort by time, so rotation and the file picker both read newest-first::

    2026-12-06-1510-before-20caches.fit   20 saved locations, on the unit before that run

Only files this module wrote are ever deleted.
"""

from __future__ import annotations

import os
import re
import time
from pathlib import Path

APP = "edge-caching"
BACKUPS = 10

# A name this module wrote: minute stamp, record count, optional collision
# suffix (two runs in one minute must not overwrite each other).
STORED = re.compile(r"^\d{4}-\d{2}-\d{2}-\d{4}-before-\d+caches(?:-\d+)?\.fit$")


def directory() -> Path:
    """The app's data directory, created on first use.

    ``XDG_DATA_HOME`` wins, so a test (or a user) can point the store somewhere
    else without the path being compiled in.
    """

    base = os.environ.get("XDG_DATA_HOME")
    root = Path(base) if base else Path.home() / ".local" / "share"
    path = root / APP
    path.mkdir(parents=True, exist_ok=True)
    return path


def keep(source, records: int) -> Path:
    """Copy a whole device file into the store and prune the oldest."""

    stamp = time.strftime("%Y-%m-%d-%H%M")
    name = f"{stamp}-before-{records}caches.fit"
    store = directory()
    target = store / name
    suffix = 1
    while target.exists():
        suffix += 1
        target = store / f"{stamp}-before-{records}caches-{suffix}.fit"
    target.write_bytes(Path(source).read_bytes())
    _prune(store)
    return target


def listing() -> list:
    """The stored files, newest first; only names this module wrote."""

    store = directory()
    return sorted((path for path in store.iterdir()
                   if STORED.match(path.name)), reverse=True)


def _prune(store: Path) -> list:
    """Drop the oldest entries beyond :data:`BACKUPS`. Returns the names gone."""

    entries = listing()
    removed = []
    for path in entries[BACKUPS:]:
        path.unlink()
        removed.append(path.name)
    return removed

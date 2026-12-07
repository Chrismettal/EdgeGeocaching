"""The cache list: what you feed the app, in either of the two formats.

Two shapes come out of geocaching.com and both are read:

* the ``.loc`` list, read by :mod:`edge_caching.loc`;
* the ``.gpx`` pocket query and the individual cache download, read by
  :mod:`edge_caching.gpx`.

The format is decided by the file's **own root element**, not by its name:
``<loc>`` goes to the first reader, ``<gpx>`` to the second, anything else is
refused and the message names the root that was found. So a pocket query saved
under a name the user chose still loads, and a file that is not a cache list is
refused even when its extension says it is.

Both readers return the same thing for the same cache - geocache code, point,
and the ``<cache name> by <uploader>`` string that becomes the record's
Description - which is what makes one session mixing a ``.loc`` list, a
pocket-query ``.gpx`` and a single download safe: a code the later file carries
is rewritten from that file either way (see :meth:`sync.Table.add_list`).

Where the formats disagree, decided this round (see ``AGENTS.md``):

* ``available``/``archived`` exist only in ``.gpx``: **read and ignored**, exactly
  like the ``type``/``difficulty``/``terrain``/``container`` fields, so an
  archived cache from a pocket query loads exactly like one from a ``.loc`` list
  and filtering happens when the file is made.
* the descriptions, hints and log entries exist only in ``.gpx`` and are never
  read at all: the only third-party text that can reach the device is the cache
  name and its uploader.

Rules shared by both readers: a waypoint whose code is a parking or reference
pseudo-code is counted and never becomes a row; a file with no geocache code in
it at all is refused, naming the pseudo-codes it saw; a waypoint with no name or
no coordinates is refused rather than guessed at.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass

#: The GPX document namespace, written by Groundspeak as the default namespace.
#: Names without it are still looked for, so a hand-made GPX parses too.
GPX_NS = "{http://www.topografix.com/GPX/1/0}"
#: The Groundspeak block inside a ``<wpt>``, a second namespace of the same file.
GSP_NS = "{http://www.groundspeak.com/cache/1/0}"


class ListError(Exception):
    """The file is not a cache list this app can use."""


@dataclass
class Cache:
    """One waypoint of the list: what a saved location is made of."""

    code: str
    name: str         # "<cache name> by <uploader>", from either format
    lat: float
    lon: float


def read_list(path: str) -> tuple[list, list]:
    """Parse the file into its caches, plus the waypoints that are not caches.

    Returns ``(caches, other)``, where ``other`` holds the parking and
    reference points by code and name - the caller reports them, because the
    status line is the only place the window can say what the file left out.

    Fails loudly rather than short: an XML file that is not a cache list, a
    waypoint with no coordinates, and a file with no geocache code at all all
    raise, because a silently smaller list is a list of rows nobody looked at.
    """

    with open(path, "rb") as handle:
        raw = handle.read()
    if len(raw) < 100:
        raise ListError(
            f"{path} is too short to be a cache list ({len(raw)} bytes)")
    try:
        root = ET.fromstring(raw.decode("utf-8", "replace"))
    except ET.ParseError as error:
        raise ListError(f"{path} is not readable XML: {error}")
    # read here and not at the top of the module: loc.py and gpx.py take
    # Cache and ListError from this module, so a top-level import is a cycle
    if root.tag == "loc":
        from .loc import read_loc
        return read_loc(root, path)
    if root.tag in (f"{GPX_NS}gpx", "gpx"):
        from .gpx import read_gpx
        return read_gpx(root, path)
    raise ListError(
        f"{path} is not a cache list this app reads: the root element is "
        f"<{root.tag.split('}')[-1]}>, expected <loc> (a Groundspeak .loc "
        f"list) or <gpx> (a Groundspeak .gpx pocket query or cache download)")


def no_caches(caches: list, other: list, path: str) -> None:
    """The refusal both readers use for a file that names no geocache.

    The pseudo-codes are named, because a ``<query>-wpts.gpx`` picked by
    mistake looks like a plausible file name and the status line is the only
    place the window can say what it actually held.
    """

    if caches:
        return

    # a GPX whose <wpt> names are cache names rather than codes lands in `other`
    # too, so each entry is cut: the status line stays one line
    codes = ", ".join(code if len(code) < 19 else f"{code[:18]}…"
                      for code, _label in other[:5])
    more = f" (+{len(other) - 5} more)" if len(other) > 5 else ""
    raise ListError(
        f"{path}: no waypoint carries a geocache code"
        + (f" - only {codes}{more}, the parking and reference points this "
           "app does not push" if other else "")
        + ": nothing to put on the device")

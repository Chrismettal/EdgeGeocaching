"""The ``.gpx`` cache list: the pocket query and the individual cache download.

Both are GPX 1.0 and both are read: the pocket query written by the site's
query download, and the single-cache file the site writes when one cache is
saved (``creator="Geocaching.js ..."``, one ``<wpt>``, and the listing text in
the document's own ``<metadata>`` - never read). A file's extension is no
part of this decision: :func:`edge_caching.lists.read_list` dispatches on the
root element, so ``<gpx>`` lands here whatever the name says.

This module also **writes** one saved location back out as a single-cache
``.gpx`` (see :func:`write_cache`), because the export has to be readable by
the same rules that made the import work: the code goes in the ``<wpt>``'s
``<name>``, the cache name and the uploader go in the Groundspeak block, joined
again as ``<cache name> by <uploader>`` - measured on the site's own
individual-cache download, which puts the cache name in ``<urlname>`` and
that same joined string in ``<desc>``. The round trip is the test:
:func:`edge_caching.lists.read_list` of a file this module wrote gives back
the same code, the same point to its 6 decimals, and byte-identical
Description text.

What is read, and what is not:

* the geocache code is the ``<wpt>``'s ``<name>``, not an attribute of it as in
  ``.loc``; ``<urlname>`` carries the same code and is not used for matching,
  because matching has exactly one source in this app;
* the point is the ``lat``/``lon`` attributes of ``<wpt>`` - a pocket query writes
  six decimals here where a ``.loc`` writes up to fifteen, and the file's own
  rounding is what the semicircle values carry, ~2 cm of the point the site
  measured (the fact that keeps coordinates out of the identity, see
  ``AGENTS.md``);
* the Description comes from ``<groundspeak:name>`` plus ``<groundspeak:owner>``,
  joined as ``<cache name> by <uploader>`` - the exact string a ``.loc``
  waypoint already carries (measured: 20 of 20 codes of a pocket query and its
  ``.loc`` twin agree there, while ``<groundspeak:placed_by>`` carries an extra
  ``", …"`` for 4 of them), which is why a code loaded from one format and
  re-sent from the other does not change the record's bytes;
* ``<groundspeak:cache>``'s ``available`` and ``archived`` are **read and
  ignored**, decided this round: an archived cache loads exactly like a live one,
  filtering happens when the file is made, and the app never deletes anything a
  list omits anyway (the Keep box);
* the ``<sym>``/``<type>`` (``Geocache``, ``Traditional Cache``, ``Park``...) and
  every description, hint, answer and log entry inside ``<groundspeak:cache>``
  are not read at all: no third-party text reaches the device beyond the cache
  name and its uploader.

Parking and reference points stay out of the app, as they have been: the
pseudo-codes (``PKxxxxx``, ``R0xxxxx``) are the same in this format, and the
companion ``<query>-wpts.gpx`` file - which holds only those - is refused by
name in the status line when it is picked by mistake. A ``<wpt>`` whose name is
a cache name rather than a code is counted with them and never pushed: a code
is never guessed at, because matching reads the code and a wrong code would sit
next to the real record on the device.
"""

from __future__ import annotations

import os
import re
from xml.sax.saxutils import escape

from .fit import GC_CODE
from .lists import Cache, GPX_NS, GSP_NS, ListError, no_caches

_WPT = f"{GPX_NS}wpt"
_NAME = f"{GPX_NS}name"
_URL_NAME = f"{GPX_NS}urlname"
_CACHED = f"{GSP_NS}cache"


def _text(scope, name: str) -> str:
    """A child element's text, "" when the element is absent.

    The namespaced name is looked for first, the plain one second: Groundspeak
    writes its block in its own namespace, and a GPX made by another tool often
    writes the same elements without a prefix.
    """

    for tag in (f"{GSP_NS}{name}", name):
        node = scope.find(tag)
        if node is not None:
            return (node.text or "").strip()
    return ""


def _label(wpt) -> str:
    """The cache name this waypoint stands for.

    ``<groundspeak:name>`` and the uploader joined the way the site writes
    them as ``.loc``'s ``<name>`` text - the string that becomes the saved
    location's Comment, byte-identical from either format. Both live **inside**
    the ``<groundspeak:cache>`` element of the ``<wpt>``, one level below the
    waypoint: searching the waypoint alone finds neither, which is why an
    empty Comment was measured here before. The uploader is the ``owner``
    element, measured against the ``.loc`` twin of the same pocket query: 20
    of 20 codes agree there, while ``placed_by`` carries an extra ``", …"``
    for 4 of them (the site's own page wording). A file with no Groundspeak
    block at all has its cache name in the GPX ``<urlname>``, and where even
    that is missing the name stays empty rather than guessed at: the table
    shows the code (:meth:`sync.Table.add_list`) and the Comment becomes the
    code, exactly what a ``.loc`` waypoint with no name text gives.
    """

    block = wpt.find(_CACHED)
    scope = block if block is not None else wpt
    cached_name = _text(scope, "name") or _text(wpt, "urlname")
    if not cached_name:
        return ""
    # measured on the pocket query and its .loc twin: the uploader part of the
    # .loc name text equals <groundspeak:owner> for all 20 codes there, while
    # <groundspeak:placed_by> carries an extra ", …" for 4 of them (the site's
    # own page wording), so owner is the uploader and placed_by is only the
    # fallback for a file that has no owner element
    uploader = _text(scope, "owner") or _text(scope, "placed_by")
    return f"{cached_name} by {uploader}" if uploader else cached_name


def read_gpx(root, path: str) -> tuple[list, list]:
    """Parse a GPX document into caches, plus the waypoints that are not caches.

    Fails loudly rather than short: a ``<wpt>`` with no name, no coordinates
    or a point that is not a number raises, so a half-parsed list cannot be
    shown as a complete one.
    """

    caches, other = [], []
    for wpt in root.iter(_WPT):
        # the code is the GPX <name>, never the Groundspeak one: findtext takes
        # the namespaced tag first and the bare one second, for a GPX written
        # without a default namespace
        code = (wpt.findtext(_NAME) or wpt.findtext("name") or "").strip().upper()
        lat, lon = wpt.get("lat"), wpt.get("lon")
        if not code or lat is None or lon is None:
            raise ListError(
                f"{path} has a <wpt> that is not usable: "
                f"{'no <name>' if not code else code!r} at lat={lat} lon={lon}"
                " - every waypoint needs a name and coordinates")
        # a parking/reference pseudo-code, or a cache name where a code was
        # expected: counted, never a row of the table (the code regex is
        # edge_caching.fit's, the one the device's own Names are tested with)
        if not GC_CODE.match(code):
            other.append((code, _label(wpt)))
            continue
        try:
            caches.append(
                Cache(code=code, name=_label(wpt), lat=float(lat), lon=float(lon)))
        except ValueError:
            raise ListError(
                f"{path}: <wpt> {code} has lat={lat!r} lon={lon!r}, "
                "which is not a point")
    no_caches(caches, other, path)
    return caches, other


# --- writing one location out ------------------------------------------

#: The one string the two formats agree on, cut back into its two parts.
#: ``rpartition`` splits at the **last** " by ", so a cache name that carries
#: the word ("Set up by the lake by the river") keeps its own text whole and
#: only the uploader comes off the end - the way the site's own ``<desc>``
#: reads. A Comment with no " by " in it has the whole string as its name and
#: no uploader, and nothing is invented for the part that is missing.
SEPARATOR = " by "

#: The six decimals every ``.gpx`` this app reads carries (the site's own
#: ``<wpt>`` lat/lon, measured). That is 3 semicircles of rounding, so a file
#: written here and pushed back later can move a point by ~2 cm: see the
#: coordinate rule in ``AGENTS.md``, and why the identity is the code anyway.
DECIMALS = 6

#: The longest cache name a file name is allowed to carry. The full text is
#: always in the file; this only keeps the name a file system can open - 255
#: bytes is the ext4 limit, and a code and a separator are already there.
NAME_LIMIT = 80


def split_comment(text: str) -> tuple:
    """``<cache name> by <uploader>`` as its two parts, "" when there is none.

    A Comment with no separator in it is all name - a saved location whose
    Comments field holds only a cache name, or only what the user typed.
    """

    head, found, tail = text.rpartition(SEPARATOR)
    return (head, tail) if found else (text, "")


def _xml(text: str) -> str:
    """Text for an XML element: escaped, and control characters cut.

    ``&``, ``<`` and ``>`` are what a cache name usually brings (a name like
    ``Rock & Roll``); a control character cannot go in an XML file at all, so
    it is dropped rather than written as something a reader would refuse.
    """

    return escape("".join(char for char in text if char >= " " or char == "\t"))


def file_name(code: str, comment: str) -> str:
    """The file name for one saved location: ``<code> - <cache name>.gpx``.

    Decided with the export: the code first, because it is the identity this
    app matches on and two files can never collide; the cache name after it,
    because a folder of bare codes is unreadable. Umlauts and spaces survive -
    the file system is UTF-8 and the device already displays cache names with
    umlauts in its Comments field. What cannot survive is a ``/``, a NUL and
    the other control characters, and the characters that turn a file name
    into a shell's problem rather than the user's - ``\\``, ``<``, ``>``,
    ``|``, ``"``, ``?`` and ``*`` - all replaced by ``-``, plus the head and
    tail spaces and dots a file system will not carry; where the Comment has
    no cache name, the code alone is the name.
    """

    name, _uploader = split_comment(comment)
    name = re.sub(r"[\\/<>\|\""
                  r"?\u0000-\u001f\u007f]", "-", name)[:NAME_LIMIT]
    name = name.strip(" .")
    stem = f"{code} - {name}" if name else code
    return f"{stem}.gpx"


def _with_extension(path: str) -> str:
    """The target the user named, with ``.gpx`` added when no name came with it.

    The save dialog's filter offers ``*.gpx``, and tkinter's fallback sets
    that extension by default, but neither is trusted to have done it: a
    target whose last part holds no dot at all gets ``.gpx`` here, which is
    where that rule has its one home. An extension that was typed stays as
    typed - ``.GPX`` and ``.gpx.txt`` are the user's choice to make.
    """

    return (path + ".gpx"
            if not os.path.splitext(os.path.basename(path))[1] else path)


def write_cache(path: str, code: str, lat: float, lon: float,
                description: str) -> tuple:
    """One saved location as a ``.gpx`` file of its own, written to ``path``.

    ``path`` is the whole target, folder and name, because the window asks
    with a **save** dialog the user answers: their accepted suggestion or
    their own typing is what lands. :func:`file_name` is what that dialog
    gets pre-filled with, and it no longer decides a name by itself here.
    The one rule that survives the typing is the extension, see
    :func:`_with_extension`.

    Shaped on the site's own individual-cache download, and only with the three
    facts a saved location actually carries: the point, the code and the
    Comment cut into name and uploader. So no ``<sym>``, ``<type>``, difficulty,
    terrain or container is written - this app never reads a cache's type and
    would be inventing one, and no description, hint or log entry exists in
    the device's file to copy. An existing file of that name is replaced,
    decided with the feature, and the caller reports which happened.

    Returns ``(path, replaced)``: the file written, and whether one was already
    there. A path that cannot be written raises ``OSError``, which the window
    puts on the status line like any other refusal.
    """

    return _write(_with_extension(path), _document(code, lat, lon,
                                                  description))


def _document(code: str, lat: float, lon: float,
              description: str) -> bytes:
    """The document's bytes: one ``<wpt>``, two namespaces, nothing else.

    The default namespace is Topografix 1/0, as every file this app reads uses,
    and ``gsp:`` is Groundspeak's block, so the file re-opens in
    :func:`edge_caching.gpx.read_gpx` and in the site's own tools. ``<name>``
    inside the waypoint is the code - the ``.gpx`` identity, see the module
    docstring - and the ``<groundspeak:cache>`` element carries the name and
    uploader one level below it, where the reader looks for them.
    """

    cache_name, uploader = split_comment(description)
    fields = []
    if cache_name:
        fields.append(f"      <gsp:name>{_xml(cache_name)}</gsp:name>")
    if uploader:
        # both elements, as the site's own download writes them: the reader
        # takes <owner> and falls back to <placed_by>, and other tools read
        # <placed_by>, so neither is left out here
        fields.append(f"      <gsp:placed_by>{_xml(uploader)}</gsp:placed_by>")
        fields.append(f"      <gsp:owner>{_xml(uploader)}</gsp:owner>")
    return (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<gpx xmlns="http://www.topografix.com/GPX/1/0"\n'
        '     xmlns:gsp="http://www.groundspeak.com/cache/1/0" version="1.0"\n'
        '     creator="Edge Caching">\n'
        f'  <wpt lat="{lat:.6f}" lon="{lon:.6f}">\n'
        f"    <name>{_xml(code)}</name>\n"
        f"    <desc>{_xml(description)}</desc>\n"
        + (f"    <urlname>{_xml(cache_name)}</urlname>\n" if cache_name else "")
        + ("    <gsp:cache/>\n" if not fields else
           "    <gsp:cache>\n" + "\n".join(fields) + "\n    </gsp:cache>\n")
        + "  </wpt>\n</gpx>\n").encode("utf-8")


def _write(path: str, payload: bytes) -> tuple:
    """Write the file and say whether it replaced one.

    The name is the user's, pre-filled by :func:`file_name`: re-saving the
    same saved location without typing over it lands on the same file, so
    the archive is refreshed in place instead of a folder filling with
    ``-2`` copies.
    """

    replaced = os.path.exists(path)
    with open(path, "wb") as handle:
        handle.write(payload)
    return path, replaced

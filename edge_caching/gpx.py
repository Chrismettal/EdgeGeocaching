"""The ``.gpx`` cache list: the pocket query and the individual cache download.

Both are GPX 1.0 and both are read: the pocket query written by the site's
query download, and the single-cache file the site writes when one cache is
saved (``creator="Geocaching.js ..."``, one ``<wpt>``, and the listing text in
the document's own ``<metadata>`` - never read). A file's extension is no
part of this decision: :func:`edge_caching.lists.read_list` dispatches on the
root element, so ``<gpx>`` lands here whatever the name says.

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

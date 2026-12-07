"""The cache list in ``.loc`` form: the Groundspeak list file you download.

Decided the round the input format reversed (the reference directory's Q&A
round 11): the files fed to this app are these ``.loc`` lists, and the
field-by-field comparison that preferred the ``.gpx`` form earlier is history,
not policy. The ``.gpx`` form came back the round it is read beside this one
(:mod:`edge_caching.gpx`), so this module is only the ``.loc`` half of what
:func:`edge_caching.lists.read_list` accepts.

Shape of the file, as read on those samples::

    <loc version="1.0" src="Groundspeak">
      <waypoint>
        <name id="GC3R6QZ"><![CDATA[Obere Ahrtalbahn – Bf. Mülheim (Eifel) by
          Bauer-Gurke]]></name>
        <coord lat="50.446933" lon="6.68395"/>
        <type>Geocache</type>
        <link text="Cache Details">http://www.geocaching.com/…?wp=GC3R6QZ</link>
        <difficulty>2</difficulty><terrain>1.5</terrain><container>2</container>
      </waypoint>

* The GC code is the ``id`` attribute of ``<name>`` - unlike the GPX form,
  where the element's text is the code and there is no ``id`` at all.
* The cache name is that element's text, CDATA included, and it is already
  ``"<cache name> by <uploader>"`` with a trailing newline that is stripped:
  that whole string is what goes into the record's Description, decided, at
  the cost of the 50-byte field cutting long names (never mid-character).
* Coordinates are decimal degrees, 6 digits in these files, so the file's own
  rounding is about 3 semicircles: measured 5 at worst against records the
  unit wrote for itself.
* ``type``/``difficulty``/``terrain``/``container``/``link`` are read and ignored.
* What ``.loc`` **cannot** say: whether a cache is archived or unavailable -
  only the GPX form carries that. Decided: every waypoint in the file is pushed,
  silently; filtering happens when the file is made.

A waypoint whose ``id`` is not a GC code (the pseudo-codes a parking or reference
point uses) is not a cache and is never pushed; the load line counts them.
"""

from __future__ import annotations

from .fit import GC_CODE
from .lists import Cache, ListError, no_caches


def read_loc(root, path: str) -> tuple[list, list]:
    """Every ``<waypoint>`` of a ``<loc>`` root: the caches and the rest.

    Called by :func:`edge_caching.lists.read_list` with the parsed root, so
    the file has already been read and shown to be XML by the time this runs;
    ``path`` is carried for the messages.
    """

    caches: list = []
    other: list = []
    for place in root.findall("waypoint"):
        name = place.find("name")
        coord = place.find("coord")
        if name is None or coord is None:
            raise ListError(
                f"{path} has a <waypoint> without a <name> or a <coord>: "
                "refusing to guess what it is")
        code = (name.get("id") or "").upper()
        label = (name.text or "").strip()
        try:
            lat = float(coord.get("lat"))
            lon = float(coord.get("lon"))
        except (TypeError, ValueError) as error:
            raise ListError(
                f"{code or '?'} in {path} has coordinates this app cannot read "
                f"({error})")
        if GC_CODE.match(code):
            caches.append(Cache(code=code, name=label, lat=lat, lon=lon))
        else:
            other.append((code or "?", label))
    no_caches(caches, other, path)
    return caches, other

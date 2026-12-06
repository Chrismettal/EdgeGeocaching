"""The cache list: a Groundspeak ``.loc`` file, the format this app takes.

Decided in round 11, against the samples in the project's reference directory:
the files fed to this app are ``.loc``, never the ``.gpx`` pocket query, and the
companion ``-wpts.gpx`` is out of scope entirely.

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

* The GC code is the ``id`` attribute of ``<name>``; the cache name is that
  element's text, CDATA included, and it is ``"<cache name> by <uploader>"``
  kept whole when it goes into the record's Description - decided, at the cost
  of the 50-byte field cutting long names (never mid-character).
* Coordinates are decimal degrees, 6 digits in these files, so the file's own
  rounding is about 3 semicircles: measured 5 at worst against records the unit
  wrote for itself.
* ``type``/``difficulty``/``terrain``/``container``/``link`` are read and ignored.
* What ``.loc`` **cannot** say: whether a cache is archived or unavailable - only
  the GPX form carried that. Decided: every waypoint in the file is pushed,
  silently; filtering happens when the file is made.

A waypoint whose ``id`` is not a GC code (the pseudo-codes a parking or reference
point uses) is not a cache and is never pushed; the load line counts them.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from dataclasses import dataclass

from .fit import GC_CODE


class LocError(Exception):
    """The file is not a cache list this app can use."""


@dataclass
class Cache:
    """One waypoint of the list: what a saved location is made of."""

    code: str
    name: str
    lat: float
    lon: float


def read_loc(path: str) -> tuple[list, list]:
    """Parse the file into caches, plus waypoints that are not caches.

    Fails loudly rather than short: an XML file that is not a ``<loc>``, a
    waypoint with no coordinates, and a file with no GC code at all all raise,
    because a silently smaller list would delete saved locations on the unit.
    """

    with open(path, "rb") as handle:
        raw = handle.read()
    if len(raw) < 100:
        raise LocError(
            f"{path} is too short to be a cache list ({len(raw)} bytes)")
    try:
        root = ET.fromstring(raw.decode("utf-8", "replace"))
    except ET.ParseError as error:
        raise LocError(f"{path} is not readable XML: {error}")
    if root.tag != "loc":
        raise LocError(
            f"{path} is not a .loc cache list: the root element is "
            f"<{root.tag}>, expected <loc>")

    caches: list = []
    other: list = []
    for place in root.findall("waypoint"):
        name = place.find("name")
        coord = place.find("coord")
        if name is None or coord is None:
            raise LocError(
                f"{path} has a <waypoint> without a <name> or a <coord>: "
                "refusing to guess what it is")
        code = (name.get("id") or "").upper()
        label = (name.text or "").strip()
        try:
            lat = float(coord.get("lat"))
            lon = float(coord.get("lon"))
        except (TypeError, ValueError) as error:
            raise LocError(
                f"{code or '?'} in {path} has coordinates this app cannot read "
                f"({error})")
        if GC_CODE.match(code):
            caches.append(Cache(code=code, name=label, lat=lat, lon=lon))
        else:
            other.append((code or "?", label))
    if not caches:
        raise LocError(
            f"{path}: no <waypoint> carries a GC code in its name id, so there "
            "is nothing to put on the device")
    return caches, other

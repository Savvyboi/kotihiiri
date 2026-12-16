"""Read a municipality's OpenStreetMap extract into overworld layers and landmark candidates.

Input is a small .osm.pbf cut from Geofabrik's Finland extract with `osmium extract` (see
scripts/overworld/fetch_sources.py). One pass with pyosmium (node locations and assembled
multipolygons); geometry is projected to EPSG:3067 and generalized in `kunta.overworld.geo`.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field

import osmium
import shapely.wkb
from shapely.geometry import Polygon

from . import geo

# Area layers: (layer, predicate on tags).
WATER = {"water", "riverbank", "reservoir", "basin"}

ROAD_CLASS = {
    "motorway": "major",
    "trunk": "major",
    "primary": "major",
    "secondary": "major",
    "motorway_link": "minor",
    "trunk_link": "minor",
    "primary_link": "minor",
    "secondary_link": "minor",
    "tertiary": "minor",
    "tertiary_link": "minor",
    "residential": "street",
    "unclassified": "street",
    "living_street": "street",
    "pedestrian": "path",
}

DINING = {"bar", "pub", "restaurant", "cafe", "nightclub", "biergarten"}
PLACES = {"suburb", "quarter", "neighbourhood", "island", "city", "town"}

# Tags kept on landmark candidates.
KEEP = (
    "name",
    "name:fi",
    "name:sv",
    "name:en",
    "wikidata",
    "wikipedia",
    "amenity",
    "leisure",
    "sport",
    "tourism",
    "historic",
    "building",
    "heritage",
    "website",
    "contact:website",
    "addr:street",
    "religion",
    "denomination",
    "man_made",
    "railway",
    "access",
    "indoor",
    "covered",
    "fee",
    "building:architecture",
    "architect",
    "start_date",
    "museum",
    "operator",
    "official_name",
    "alt_name",
    "short_name",
    "place_of_worship",
)


def area_layer(tags) -> str | None:
    natural, landuse, leisure, waterway = (tags.get(k) for k in ("natural", "landuse", "leisure", "waterway"))
    if natural == "water" or waterway == "riverbank" or landuse in ("reservoir", "basin"):
        return None if tags.get("water") in ("wastewater", "sewage") else "water"
    if landuse == "forest" or natural == "wood":
        return "forest"
    if leisure in ("park", "garden", "golf_course", "recreation_ground") or landuse in (
        "grass",
        "recreation_ground",
        "village_green",
        "cemetery",
        "allotments",
    ):
        return "park"
    if landuse in ("farmland", "meadow") or natural in ("grassland", "heath"):
        return "farmland"
    if natural in ("beach", "sand", "bare_rock"):
        return "beach"
    if tags.get("aeroway") in ("runway", "taxiway", "apron"):
        return "airport"
    if tags.get("highway") == "pedestrian" or tags.get("place") == "square":
        return "plaza"
    return None


def is_candidate(tags) -> bool:
    """Could this object be a landmark on the map (before ranking)?"""
    amenity, leisure, tourism, historic = (tags.get(k) for k in ("amenity", "leisure", "tourism", "historic"))
    if amenity in (
        "townhall",
        "library",
        "marketplace",
        "theatre",
        "arts_centre",
        "public_bath",
        "concert_hall",
    ):
        return True
    if amenity == "place_of_worship":
        return bool(tags.get("name")) and bool(
            tags.get("wikidata") or tags.get("heritage") or tags.get("historic")
        )
    if leisure in ("water_park",) or (leisure == "sports_centre" and "swimming" in (tags.get("sport") or "")):
        return True
    if leisure == "swimming_pool" and tags.get("name") and tags.get("access") not in ("private", "customers"):
        return True
    if leisure == "stadium" and tags.get("wikidata"):
        return True
    if tourism in ("museum", "gallery", "zoo", "theme_park", "aquarium"):
        return True
    if tourism in ("attraction", "artwork") and tags.get("wikidata"):
        return True
    if historic in (
        "castle",
        "fort",
        "manor",
        "church",
        "monument",
        "city_gate",
        "ruins",
        "ship",
        "building",
    ):
        return bool(tags.get("name"))
    if tags.get("man_made") in ("tower", "lighthouse", "water_tower") and tags.get("wikidata"):
        return True
    if tags.get("building") in ("cathedral", "church", "train_station") and tags.get("name"):
        return True
    return bool(tags.get("railway") == "station" and tags.get("wikidata"))


@dataclass
class Collected:
    areas: dict[str, list] = field(default_factory=lambda: defaultdict(list))
    buildings: list = field(default_factory=list)
    coast: list = field(default_factory=list)
    rivers: list = field(default_factory=list)
    streams: list = field(default_factory=list)
    roads: dict[str, list] = field(default_factory=lambda: defaultdict(list))
    rail: list = field(default_factory=list)
    tram: list = field(default_factory=list)
    ferry: list = field(default_factory=list)
    candidates: list[dict] = field(default_factory=list)
    dining: list[dict] = field(default_factory=list)
    places: list[dict] = field(default_factory=list)
    boundary: Polygon | None = None


def _tags(tags) -> dict[str, str]:
    return {k: tags[k] for k in KEEP if k in tags}


class _Handler(osmium.SimpleHandler):
    def __init__(self, detail: Polygon, boundary_ref: str, boundary_name: str) -> None:
        super().__init__()
        self.wkb = osmium.geom.WKBFactory()
        self.detail = detail
        self.boundary_ref = boundary_ref
        self.boundary_name = boundary_name
        self.out = Collected()

    # Geometry helpers; return None for broken geometry rather than failing the run.
    def _poly(self, area):
        try:
            return geo.to_3067(shapely.wkb.loads(self.wkb.create_multipolygon(area), hex=True))
        except Exception:  # noqa: BLE001 — invalid OSM multipolygons are common and skipped
            return None

    def _line(self, way):
        try:
            return geo.to_3067(shapely.wkb.loads(self.wkb.create_linestring(way), hex=True))
        except Exception:  # noqa: BLE001
            return None

    def _point(self, lon: float, lat: float) -> tuple[float, float]:
        return geo.lonlat_to_xy(lon, lat)

    def node(self, n) -> None:
        t = n.tags
        if not len(t):
            return
        x, y = self._point(n.location.lon, n.location.lat)
        self._point_feature(f"node/{n.id}", t, x, y, 0.0)

    def _point_feature(self, oid: str, t, x: float, y: float, area_m2: float) -> None:
        if t.get("amenity") in DINING:
            self.out.dining.append(
                {
                    "id": oid,
                    "kind": t["amenity"],
                    "name": t.get("name", ""),
                    "street": t.get("addr:street", ""),
                    "xy": [round(x), round(y)],
                }
            )
        if t.get("place") in PLACES and t.get("name"):
            self.out.places.append(
                {
                    "id": oid,
                    "place": t["place"],
                    "names": {k: t[k] for k in ("name", "name:fi", "name:sv", "name:en") if k in t},
                    "xy": [round(x), round(y)],
                    "area": round(area_m2),
                }
            )
        if is_candidate(t):
            self.out.candidates.append(
                {"id": oid, "tags": _tags(t), "xy": [round(x), round(y)], "area": round(area_m2)}
            )

    def way(self, w) -> None:
        t = w.tags
        if not len(t):
            return
        if t.get("natural") == "coastline":
            if (g := self._line(w)) is not None:
                self.out.coast.append(g)
            return
        tunnel = t.get("tunnel") not in (None, "no")
        hw = t.get("highway")
        if hw in ROAD_CLASS and not tunnel and t.get("area") != "yes":
            if (g := self._line(w)) is not None:
                self.out.roads[ROAD_CLASS[hw]].append(g)
            return
        rw = t.get("railway")
        if rw in ("rail", "light_rail") and not t.get("service") and not tunnel:
            if (g := self._line(w)) is not None:
                self.out.rail.append(g)
            return
        if rw == "tram" and not tunnel:
            if (g := self._line(w)) is not None:
                self.out.tram.append(g)
            return
        ww = t.get("waterway")
        if ww in ("river", "canal") and not tunnel:
            if (g := self._line(w)) is not None:
                self.out.rivers.append(g)
            return
        if ww == "stream" and not tunnel:
            if (g := self._line(w)) is not None:
                self.out.streams.append(g)
            return
        if t.get("route") == "ferry" and (g := self._line(w)) is not None:
            self.out.ferry.append(g)

    def area(self, a) -> None:
        t = a.tags
        if not len(t):
            return
        layer = area_layer(t)
        building = t.get("building") not in (None, "no") and not t.get("building:part")
        candidate = is_candidate(t) or t.get("place") in PLACES or t.get("amenity") in DINING
        boundary = (
            t.get("boundary") == "administrative"
            and t.get("admin_level") == "8"
            and (t.get("ref") == self.boundary_ref or t.get("name") == self.boundary_name)
        )
        if not (layer or building or candidate or boundary):
            return
        g = self._poly(a)
        if g is None or g.is_empty:
            return
        if boundary:
            self.out.boundary = g
            return
        if layer:
            self.out.areas[layer].append(g)
        if building and g.intersects(self.detail):
            self.out.buildings.append(g)
        if candidate:
            p = g.representative_point()
            oid = f"{'way' if a.from_way() else 'relation'}/{a.orig_id()}"
            self._point_feature(oid, t, p.x, p.y, g.area)


def collect(pbf_path: str, detail: Polygon, boundary_ref: str, boundary_name: str) -> Collected:
    h = _Handler(detail, boundary_ref, boundary_name)
    h.apply_file(pbf_path, locations=True, idx="flex_mem")
    return h.out

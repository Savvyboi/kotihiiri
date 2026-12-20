"""Municipality boundaries for the site map (/kartta/), from Statistics Finland's open WFS.

Statistics Finland publishes the statistical municipality division each year as open data
(CC BY 4.0) at geo.stat.fi. Two layers are used:

- `kunta4500k_{year}`, generalized for 1:4,500,000, for the whole country;
- `kunta1000k_{year}`, generalized for 1:1,000,000, for the capital-region inset, where the
  municipalities are too small to see on the whole-country map.

Both are fetched in ETRS-TM35FIN (EPSG:3067), a planar projection in metres, so the coordinates
become SVG coordinates by flipping the y axis; no map projection library is needed. Output is
`site/src/data/municipality-map.json`: one SVG path per municipality, in units of 100 m, with
the municipality code and names. Same input gives byte-identical output (PLAN.md §2.2 rule 10).
"""

from __future__ import annotations

import math
import re
import unicodedata
from collections.abc import Iterable

WFS = "https://geo.stat.fi/geoserver/tilastointialueet/wfs"
SOURCE_NAME = "Tilastokeskus, kuntajako (geo.stat.fi)"
LICENCE = "CC BY 4.0"
UNIT_M = 100  # one SVG unit = 100 m

# Capital-region inset in EPSG:3067 metres (min E, min N, max E, max N): Kirkkonummi to Sipoo,
# the coast to Nurmijärvi and Järvenpää.
INSET_BBOX = (352_000, 6_660_000, 418_000, 6_718_000)


def capabilities_layers(xml: str) -> list[str]:
    """Feature type names listed in a WFS GetCapabilities document."""
    return sorted(set(re.findall(r"<(?:wfs:)?Name>([^<]+)</(?:wfs:)?Name>", xml)))


def newest_layer(layers: Iterable[str], scale: str, prefix: str = "kunta") -> tuple[str, int]:
    """Newest `tilastointialueet:{prefix}{scale}_{year}` layer, e.g. scale `4500k`; prefix `kunta`
    (municipalities) or `hyvinvointialue` (wellbeing services counties, PLAN.md §23.6)."""
    pat = re.compile(rf"^(?:tilastointialueet:)?{prefix}{scale}_(\d{{4}})$")
    found = sorted((int(m.group(1)), name) for name in layers if (m := pat.match(name)))
    if not found:
        raise ValueError(f"no {prefix}{scale} layer in the WFS capabilities")
    year, name = found[-1]
    return (name if ":" in name else f"tilastointialueet:{name}"), year


def feature_url(layer: str, bbox: tuple[int, int, int, int] | None = None) -> str:
    url = (
        f"{WFS}?service=WFS&version=2.0.0&request=GetFeature&typeNames={layer}"
        "&outputFormat=application/json&srsName=EPSG:3067"
    )
    if bbox:
        url += "&bbox=" + ",".join(str(v) for v in bbox) + ",EPSG:3067"
    return url


def _rings(geometry: dict) -> list[list[list[float]]]:
    if geometry["type"] == "Polygon":
        return list(geometry["coordinates"])
    if geometry["type"] == "MultiPolygon":
        return [ring for poly in geometry["coordinates"] for ring in poly]
    raise ValueError(f"unexpected geometry {geometry['type']}")


def _is_planar(rings: list[list[list[float]]]) -> bool:
    x, y = rings[0][0][:2]
    return 50_000 < x < 800_000 and 6_500_000 < y < 7_900_000


def svg_path(geometry: dict, origin: tuple[int, int]) -> str:
    """SVG path data for a (Multi)Polygon in EPSG:3067, in UNIT_M units from `origin` (min E, max N).

    Coordinates are rounded to whole units before taking differences, so relative moves never drift.
    """
    rings = _rings(geometry)
    if not _is_planar(rings):
        raise ValueError("coordinates are not EPSG:3067 metres (was srsName ignored?)")
    ox, oy = origin
    parts: list[str] = []
    for ring in rings:
        pts: list[tuple[int, int]] = []
        for x, y, *_ in ring:
            p = (round((x - ox) / UNIT_M), round((oy - y) / UNIT_M))
            if not pts or p != pts[-1]:
                pts.append(p)
        if len(pts) > 1 and pts[0] == pts[-1]:
            pts.pop()
        if len(pts) < 3:
            continue  # an islet smaller than one unit
        cmd = [f"M{pts[0][0]} {pts[0][1]}l"]
        prev = pts[0]
        steps = []
        for p in pts[1:]:
            steps.append(f"{p[0] - prev[0]} {p[1] - prev[1]}")
            prev = p
        parts.append(cmd[0] + " ".join(steps) + "z")
    # SVG accepts "1 -2" as "1-2"; drop the space before a minus to save bytes.
    return re.sub(r" -", "-", "".join(parts))


def _polygons(geometry: dict) -> list[list[list[list[float]]]]:
    return [geometry["coordinates"]] if geometry["type"] == "Polygon" else list(geometry["coordinates"])


def _seg_dist(px: float, py: float, ax: float, ay: float, bx: float, by: float) -> float:
    dx, dy = bx - ax, by - ay
    t = 0.0 if dx == dy == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    return math.hypot(px - ax - t * dx, py - ay - t * dy)


def _inside_dist(px: float, py: float, rings: list[list[list[float]]]) -> float:
    """Distance from a point to the polygon's edges, negative outside (even-odd over all rings)."""
    inside = False
    best = math.inf
    for ring in rings:
        for (ax, ay, *_), (bx, by, *_) in zip(ring, ring[1:], strict=False):
            if (ay > py) != (by > py) and px < (bx - ax) * (py - ay) / (by - ay) + ax:
                inside = not inside
            best = min(best, _seg_dist(px, py, ax, ay, bx, by))
    return best if inside else -best


def label_point(geometry: dict, steps: int = 24) -> tuple[float, float]:
    """A point well inside the largest polygon, for a name label: the grid point farthest from any
    edge, refined once on a finer grid around it. Unlike a centroid it never lands in a hole
    (Kauniainen inside Espoo) or outside a crescent-shaped municipality."""

    def area(ring: list[list[float]]) -> float:
        return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(ring, ring[1:], strict=False))) / 2

    rings = max(_polygons(geometry), key=lambda poly: area(poly[0]))
    xs = [p[0] for p in rings[0]]
    ys = [p[1] for p in rings[0]]
    x0, y0, w, h = min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys)
    best = (-math.inf, x0 + w / 2, y0 + h / 2)
    for _ in range(2):
        cand = [
            (
                _inside_dist(x0 + w * (i + 0.5) / steps, y0 + h * (j + 0.5) / steps, rings),
                x0 + w * (i + 0.5) / steps,
                y0 + h * (j + 0.5) / steps,
            )
            for i in range(steps)
            for j in range(steps)
        ]
        best = max([best, *cand])
        w, h = 2 * w / steps, 2 * h / steps
        x0, y0 = best[1] - w / 2, best[2] - h / 2
    return best[1], best[2]


def fold(name: str) -> str:
    text = unicodedata.normalize("NFKD", name.casefold())
    return "".join(ch for ch in text if not unicodedata.combining(ch)).strip()


def match_ids(features: list[dict], municipalities: dict[str, dict]) -> dict[str, str]:
    """Municipality code → our id (config/municipalities.yaml), matched on Finnish or Swedish name.

    Raises if any of our municipalities finds no boundary, so a rename can't silently drop one.
    """
    by_name: dict[str, str] = {}
    for f in features:
        p = f["properties"]
        for key in ("nimi", "namn"):
            for part in str(p.get(key) or "").split(" - "):
                if part.strip():
                    by_name.setdefault(fold(part), p["kunta"])
    out: dict[str, str] = {}
    missing = []
    for mid, m in municipalities.items():
        code = next(
            (by_name[fold(n)] for n in (m.get("name_fi"), m.get("name_sv")) if n and fold(n) in by_name), None
        )
        if code is None:
            missing.append(mid)
        else:
            out[code] = mid
    if missing:
        raise ValueError("no boundary found for: " + ", ".join(sorted(missing)))
    return out


def _bounds(features: list[dict]) -> tuple[float, float, float, float]:
    xs: list[float] = []
    ys: list[float] = []
    for f in features:
        for ring in _rings(f["geometry"]):
            for x, y, *_ in ring:
                xs.append(x)
                ys.append(y)
    return min(xs), min(ys), max(xs), max(ys)


def build_map(
    country: dict,
    inset: dict | None,
    municipalities: dict[str, dict],
    *,
    year: int,
    layers: list[str],
) -> dict:
    """The site's map file from the two GeoJSON FeatureCollections."""
    feats = sorted(country["features"], key=lambda f: f["properties"]["kunta"])
    ids = match_ids(feats, municipalities)
    minx, miny, maxx, maxy = _bounds(feats)
    origin = (int(minx // UNIT_M * UNIT_M), int(-(-maxy // UNIT_M) * UNIT_M))
    width = round((maxx - origin[0]) / UNIT_M) + 1
    height = round((origin[1] - miny) / UNIT_M) + 1

    def rows(fs: list[dict], labels: bool = False) -> list[dict]:
        out = []
        for f in sorted(fs, key=lambda f: f["properties"]["kunta"]):
            p = f["properties"]
            row = {"code": p["kunta"], "name_fi": p.get("nimi") or "", "d": svg_path(f["geometry"], origin)}
            if p.get("namn") and p.get("namn") != p.get("nimi"):
                row["name_sv"] = p["namn"]
            if p["kunta"] in ids:
                row["id"] = ids[p["kunta"]]
            if labels:
                lx, ly = label_point(f["geometry"])
                row["label"] = [round((lx - origin[0]) / UNIT_M), round((origin[1] - ly) / UNIT_M)]
            out.append(row)
        return out

    result = {
        "source": SOURCE_NAME,
        "source_url": WFS,
        "licence": LICENCE,
        "year": year,
        "layers": layers,
        "unit_m": UNIT_M,
        "viewbox": [0, 0, width, height],
        "municipalities": rows(feats),
    }
    if inset is not None:
        bx0, by0, bx1, by1 = INSET_BBOX
        result["inset"] = {
            "viewbox": [
                round((bx0 - origin[0]) / UNIT_M),
                round((origin[1] - by1) / UNIT_M),
                round((bx1 - bx0) / UNIT_M),
                round((by1 - by0) / UNIT_M),
            ],
            "municipalities": rows(inset["features"], labels=True),
        }
    return result


# ---- Wellbeing services counties (PLAN.md §23.6) ---------------------------------------------------
# Statistics Finland's `hyvinvointialue{scale}_{year}` layers hold the 21 counties plus Helsinki
# (which organises the services itself) and Åland. Which municipality belongs to which county is
# read from the same geometry: the county polygon that holds the municipality's label point.

REGION_CODE_KEYS = ("hyvinvointialue", "hyvinvointialue_koodi", "kood", "koodi")


def _contains(rings: list[list[list[float]]], x: float, y: float) -> bool:
    return _inside_dist(x, y, rings) > 0


# Åland's 16 municipalities: no wellbeing services county (Åland organises these services itself).
_ALAND = {
    "035",
    "043",
    "060",
    "062",
    "065",
    "076",
    "170",
    "295",
    "318",
    "417",
    "438",
    "478",
    "736",
    "766",
    "771",
    "941",
}


def _dist2(pt, x: float, y: float) -> float:
    return (pt[0] - x) ** 2 + (pt[1] - y) ** 2


def region_membership(
    region_fc: dict, country_fc: dict, regions: dict[str, dict], *, year: int, layer: str
) -> dict:
    """site/src/data/region-municipalities.json from the county and municipality layers.

    `regions` is config/regions.yaml's `regions` mapping (matched on name_fi / name_sv). Raises if a
    county finds no polygon or a municipality falls in none, so a reform can't silently drop one.
    """
    by_name: dict[str, str] = {}
    for rid, r in regions.items():
        for key in ("name_fi", "name_sv", "short_fi", "short_sv"):
            if r.get(key):
                by_name[fold(r[key])] = rid
    polys: list[tuple[str, list[list[list[float]]]]] = []
    seen: set[str] = set()
    for f in region_fc["features"]:
        p = f["properties"]
        names = [str(p.get(k) or "") for k in ("nimi", "namn", "name")]
        rid = next((by_name[fold(n)] for n in names if n and fold(n) in by_name), None)
        if rid is None:
            joined = " ".join(names).casefold()
            if "helsin" in joined:
                rid = "@helsinki"
            elif "ahvenanmaa" in joined or "åland" in joined:
                rid = "@aland"
            else:
                raise ValueError(f"unknown county in {layer}: {names}")
        seen.add(rid)
        for poly in _polygons(f["geometry"]):
            polys.append((rid, poly))
    missing = sorted(set(regions) - seen)
    if missing:
        raise ValueError("no county boundary for: " + ", ".join(missing))
    out: dict[str, list[str]] = {rid: [] for rid in sorted(regions)}
    self_: list[str] = []
    aland: list[str] = []
    for f in sorted(country_fc["features"], key=lambda f: f["properties"]["kunta"]):
        code = f["properties"]["kunta"]
        x, y = label_point(f["geometry"])
        rid = next((r for r, poly in polys if _contains(poly, x, y)), None)
        if rid is None and code in _ALAND:
            rid = "@aland"
        if rid is None:  # a coastal label point just outside the generalised county outline
            rid = min(
                polys,
                key=lambda rp: min(_dist2(pt, x, y) for ring in rp[1] for pt in ring),
            )[0]
        (self_ if rid == "@helsinki" else aland if rid == "@aland" else out[rid]).append(code)
    return {
        "_comment": "Kunta -> hyvinvointialue (PLAN.md §23.6), written by scripts/fetch_municipality_map.py "
        "from Statistics Finland's county boundaries (municipality label point in county polygon).",
        "aland": aland,
        "generated": layer,
        "regions": out,
        "self": {"helsinki": self_},
        "source": SOURCE_NAME.replace("kuntajako", "hyvinvointialueet"),
        "source_url": WFS,
        "year": year,
    }


def region_map(region_fc: dict, country_fc: dict, membership: dict, *, year: int, layer: str) -> dict:
    """site/src/data/region-map.json: one SVG outline per county in the municipality map's frame,
    keyed by our region id (from `membership`), for the alueet level of /kartta/."""
    feats = country_fc["features"]
    minx, _miny, _maxx, maxy = _bounds(feats)
    origin = (int(minx // UNIT_M * UNIT_M), int(-(-maxy // UNIT_M) * UNIT_M))
    code_to_region = {c: r for r, codes in membership["regions"].items() for c in codes}
    code_to_region.update({c: "helsinki" for c in membership["self"]["helsinki"]})
    muni_points = {
        f["properties"]["kunta"]: label_point(f["geometry"])
        for f in feats
        if f["properties"]["kunta"] in code_to_region
    }
    rows = []
    for f in region_fc["features"]:
        rings = [ring for poly in _polygons(f["geometry"]) for ring in poly]
        rid = next((code_to_region[c] for c, (x, y) in muni_points.items() if _contains(rings, x, y)), None)
        if rid is None:
            continue  # Åland: drawn from the municipality layer
        rows.append({"id": rid, "d": svg_path(f["geometry"], origin)})
    return {
        "source": SOURCE_NAME.replace("kuntajako", "hyvinvointialueet"),
        "source_url": WFS,
        "licence": LICENCE,
        "year": year,
        "layer": layer,
        "unit_m": UNIT_M,
        "regions": sorted(rows, key=lambda r: r["id"]),
    }

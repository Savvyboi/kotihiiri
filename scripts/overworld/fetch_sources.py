"""Fetch and cut the open data behind the overworld maps; write data/overworld/src/{slug}.json.

Runs on GitHub Actions (.github/workflows/overworld.yml): the build environment and the
sandboxes cannot reach these hosts. Every request goes through the polite client (robots.txt,
1 request/second per host). Sources (docs/overworld-architecture.md):

- OpenStreetMap, Geofabrik's Finland extract (ODbL): one ~800 MB download, cached in
  .cache/overworld/ between runs, cut per municipality with osmium-tool, read with pyosmium.
- LIPAS (University of Jyväskylä, CC BY 4.0): swimming halls, spas and outdoor pools.
- Kirjastot.fi Kirkanta v4 (CC0): public libraries.
- Wikidata (CC0): sitelink counts and labels of tagged landmarks, for ranking and English names.

LIPAS, Kirkanta and Wikidata are enrichment: if one fails, the map is built from OSM alone and the
failure is recorded in the output's `sources`. Usage:

    python scripts/overworld/fetch_sources.py [--download-only] [slug ...]

The Finland extract is fetched at most once a month (the workflow caches it by month); robots
exception approved by Savvas on 2026-12-16 (config/project.yaml).
"""

from __future__ import annotations

import json
import logging
import subprocess
import sys
from pathlib import Path
from urllib.parse import quote, urlencode, urlsplit

import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from kunta import jsonio  # noqa: E402
from kunta.config import load_project  # noqa: E402
from kunta.http import FetchFailed, PoliteClient, RobotsDisallowed  # noqa: E402
from kunta.overworld import geo, osm  # noqa: E402

CACHE = ROOT / ".cache" / "overworld"
OUT = ROOT / "data" / "overworld" / "src"
log = logging.getLogger("overworld")

# Area layers: (layer, detail tolerance m, detail min area m², outside tolerance, outside min area,
# detail only). Inside the detail box shapes are kept finer; outside it, only what reads at the
# whole-municipality zoom.
AREA_LAYERS = [
    ("water", 4, 800, 10, 6000, False),
    ("forest", 6, 3000, 22, 40000, False),
    ("park", 3, 1500, 15, 15000, False),
    ("farmland", 8, 8000, 25, 40000, False),
    ("beach", 3, 500, 0, 0, True),
    ("airport", 8, 2000, 15, 20000, False),
    ("plaza", 2, 300, 0, 0, True),
]
# (layer, tolerance m, min length m, detail only)
LINE_LAYERS = [
    ("major", 8, 0, False),
    ("minor", 6, 120, False),
    ("street", 3, 30, True),
    ("path", 3, 40, True),
    ("rail", 6, 50, False),
    ("tram", 3, 30, True),
    ("rivers", 6, 50, False),
    ("streams", 5, 150, True),
    ("ferry", 25, 300, False),
]


def run(cmd: list[str]) -> None:
    log.info("$ %s", " ".join(cmd))
    subprocess.run(cmd, check=True)


def extract_date(pbf: Path) -> str:
    """The extract's replication timestamp (osmium fileinfo), as the maps' `generatedAt`."""
    out = subprocess.run(
        ["osmium", "fileinfo", "-g", "header.option.osmosis_replication_timestamp", str(pbf)],
        check=False,
        capture_output=True,
        text=True,
    )
    return out.stdout.strip()


def admin_boundaries(pbf: Path) -> Path:
    out = CACHE / "admin8.osm.pbf"
    if not out.exists() or out.stat().st_mtime < pbf.stat().st_mtime:
        run(["osmium", "tags-filter", str(pbf), "r/admin_level=8", "-o", str(out), "--overwrite"])
    return out


class _Bounds(osm.osmium.SimpleHandler):
    def __init__(self, wanted: dict[str, str]) -> None:
        super().__init__()
        self.wanted = wanted  # code -> name
        self.wkb = osm.osmium.geom.WKBFactory()
        self.found: dict[str, tuple[float, float, float, float]] = {}

    def area(self, a) -> None:
        t = a.tags
        if t.get("boundary") != "administrative" or t.get("admin_level") != "8":
            return
        for code, name in self.wanted.items():
            if t.get("ref") == code or t.get("name") == name:
                g = osm.shapely.wkb.loads(self.wkb.create_multipolygon(a), hex=True)
                self.found[code] = g.bounds


def municipality_bounds(
    admin_pbf: Path, wanted: dict[str, str]
) -> dict[str, tuple[float, float, float, float]]:
    h = _Bounds(wanted)
    h.apply_file(str(admin_pbf), locations=True, idx="flex_mem")
    return h.found


def fetch_lipas(client: PoliteClient, url: str, code: str) -> dict:
    """Swimming halls (3110), spas (3130) and outdoor pools (3210) of one municipality."""
    items: list[dict] = []
    page = 1
    while page <= 10:
        q = urlencode(
            {"city-codes": int(code), "type-codes": "3110,3130,3210", "page-size": 100, "page": page}
        )
        resp = client.get(f"{url}?{q}")
        if resp.status != 200:
            return {"status": f"HTTP {resp.status}", "items": items}
        body = json.loads(resp.text)
        for it in body.get("items", []):
            pt = _first_point(it.get("location", {}).get("geometries"))
            if not pt:
                continue
            items.append(
                {
                    "lipas_id": it.get("lipas-id"),
                    "name": it.get("name"),
                    "name_en": (it.get("name-localized") or {}).get("en"),
                    "name_sv": (it.get("name-localized") or {}).get("se")
                    or (it.get("name-localized") or {}).get("sv"),
                    "type_code": (it.get("type") or {}).get("type-code"),
                    "www": it.get("www"),
                    "status": it.get("status"),
                    "lonlat": [round(pt[0], 5), round(pt[1], 5)],
                }
            )
        pag = body.get("pagination") or {}
        if page >= int(pag.get("total-pages") or 1):
            break
        page += 1
    items.sort(key=lambda i: str(i["lipas_id"]))
    return {"status": "ok", "items": items}


def _first_point(geoms) -> tuple[float, float] | None:
    feats = (geoms or {}).get("features") if isinstance(geoms, dict) else geoms
    for f in feats or []:
        g = f.get("geometry") or {}
        c = g.get("coordinates")
        if g.get("type") == "Point" and c:
            return c[0], c[1]
        if g.get("type") == "Polygon" and c:
            ring = c[0]
            return sum(p[0] for p in ring) / len(ring), sum(p[1] for p in ring) / len(ring)
        if g.get("type") == "LineString" and c:
            return c[len(c) // 2][0], c[len(c) // 2][1]
    return None


def fetch_kirkanta(client: PoliteClient, url: str, name_fi: str) -> dict:
    q = urlencode({"city.name": name_fi, "type": "municipal", "limit": 100, "lang": "fi"})
    resp = client.get(f"{url}?{q}")
    if resp.status != 200:
        return {"status": f"HTTP {resp.status}", "items": []}
    body = json.loads(resp.text)
    raw = body.get("items") or body.get("data") or []
    items = []
    for it in raw:
        c = it.get("coordinates") or {}
        lat, lon = c.get("lat"), c.get("lon")
        if lat is None or lon is None:
            continue
        flags = {k: v for k, v in it.items() if isinstance(v, bool)}
        items.append(
            {
                "kirkanta_id": it.get("id"),
                "name": it.get("name"),
                "slug": it.get("slug"),
                "type": it.get("type"),
                "flags": flags,
                "lonlat": [round(float(lon), 5), round(float(lat), 5)],
            }
        )
    if raw:
        log.info("kirkanta keys of first item: %s", sorted(raw[0].keys()))
    items.sort(key=lambda i: str(i["kirkanta_id"]))
    return {"status": "ok", "items": items}


def fetch_wikidata(client: PoliteClient, url: str, qids: list[str]) -> dict:
    out: dict[str, dict] = {}
    for i in range(0, len(qids), 150):
        chunk = qids[i : i + 150]
        values = " ".join(f"wd:{q}" for q in chunk)
        sparql = (
            "SELECT ?item ?sl ?fi ?sv ?en WHERE { VALUES ?item { " + values + " } "
            "?item wikibase:sitelinks ?sl . "
            'OPTIONAL { ?item rdfs:label ?fi FILTER(LANG(?fi) = "fi") } '
            'OPTIONAL { ?item rdfs:label ?sv FILTER(LANG(?sv) = "sv") } '
            'OPTIONAL { ?item rdfs:label ?en FILTER(LANG(?en) = "en") } }'
        )
        resp = client.get(f"{url}?format=json&query={quote(sparql)}")
        if resp.status != 200:
            return {"status": f"HTTP {resp.status}", "items": out}
        for b in json.loads(resp.text)["results"]["bindings"]:
            q = b["item"]["value"].rsplit("/", 1)[1]
            out[q] = {
                "sitelinks": int(b["sl"]["value"]),
                **{lang: b[lang]["value"] for lang in ("fi", "sv", "en") if lang in b},
            }
    return {"status": "ok", "items": dict(sorted(out.items()))}


def build_source(
    slug: str, entry: dict, muni: dict, bounds: tuple, pbf: Path, client: PoliteClient, cfg: dict
) -> dict:
    code = entry["code"]
    w, s, e, n = bounds
    ext = CACHE / f"{slug}.osm.pbf"
    # The map frame is a box in EPSG:3067 plus 1 km, which reaches past a lon/lat box at its corners
    # (grid convergence). Pad generously: a coastline way cut off by the extract leaves a gap that
    # merges land and sea into one face.
    pad = 0.1
    run(
        [
            "osmium",
            "extract",
            "-b",
            f"{w - pad},{s - pad},{e + pad},{n + pad}",
            "-s",
            "smart",
            str(pbf),
            "-o",
            str(ext),
            "--overwrite",
        ]
    )
    mx0, my0, mx1, my1 = geo.bbox_xy(bounds)
    muni_frame = geo.frame((mx0 - 1000, my0 - 1000, mx1 + 1000, my1 + 1000))
    detail_bounds = geo.bbox_xy(entry["detail_bbox"])
    detail = geo.frame(detail_bounds)
    log.info("%s: reading %s", slug, ext.name)
    c = osm.collect(str(ext), detail, code, muni["name_fi"])
    origin = (round(mx0 - 1000), round(my1 + 1000))

    layers: dict[str, str] = {}
    outside = muni_frame.difference(detail)

    def two_level(
        shapes: list, tol: float, min_area: float, otol: float, omin: float, detail_only: bool
    ) -> str:
        fine = geo.generalize(shapes, detail, tol, min_area)
        coarse = [] if detail_only else geo.generalize(shapes, outside, otol, omin)
        return geo.path_data([*fine, *coarse], origin)

    sea = geo.sea_from_coastline(c.coast, muni_frame)
    layers["sea"] = two_level(sea, 4, 800, 10, 6000, False)
    for name, tol, min_area, otol, omin, detail_only in AREA_LAYERS:
        layers[name] = two_level(c.areas.get(name, []), tol, min_area, otol, omin, detail_only)
    blocks = geo.generalize(c.buildings, detail, 4, 300, grow=8)
    layers["blocks"] = geo.path_data(blocks, origin)
    line_src = {
        **c.roads,
        "rail": c.rail,
        "tram": c.tram,
        "rivers": c.rivers,
        "streams": c.streams,
        "ferry": c.ferry,
    }
    for name, tol, min_len, detail_only in LINE_LAYERS:
        clip = detail if detail_only else muni_frame
        layers[name] = geo.path_data(geo.generalize_lines(line_src.get(name, []), clip, tol, min_len), origin)
    boundary = c.boundary.simplify(15) if c.boundary is not None else None
    ferry_lines = geo.generalize_lines(c.ferry, muni_frame, 25, 300)
    # Open water inside the detail box, for ambient boats when no ferry route crosses the view.
    open_water = [g.intersection(detail) for g in [*sea, *c.areas.get("water", [])] if g.intersects(detail)]
    open_water = sorted((g for g in open_water if g.area >= 150_000), key=lambda g: -g.area)[:4]
    water_spots = [[round(p.x), round(p.y)] for p in (g.representative_point() for g in open_water)]

    qids = sorted(
        {
            cand["tags"]["wikidata"]
            for cand in c.candidates
            if cand["tags"].get("wikidata", "").startswith("Q")
        }
    )
    sources = cfg["sources"]

    def guarded(fn, *args) -> dict:
        try:
            return fn(client, *args)
        except (FetchFailed, RobotsDisallowed, ValueError, KeyError) as exc:
            log.warning("%s: %s failed: %s", slug, fn.__name__, exc)
            why = "robots.txt" if isinstance(exc, RobotsDisallowed) else str(exc)[:120]
            return {"status": f"failed: {why}", "items": [] if fn is not fetch_wikidata else {}}

    lipas = guarded(fetch_lipas, sources["lipas"], code)
    kirkanta = guarded(fetch_kirkanta, sources["kirkanta"], muni["name_fi"])
    wikidata = (
        guarded(fetch_wikidata, sources["wikidata_sparql"], qids) if qids else {"status": "ok", "items": {}}
    )
    log.info(
        "%s: %d candidates, %d dining, %d places, lipas %s (%d), kirkanta %s (%d), wikidata %s (%d)",
        slug,
        len(c.candidates),
        len(c.dining),
        len(c.places),
        lipas["status"],
        len(lipas["items"]),
        kirkanta["status"],
        len(kirkanta["items"]),
        wikidata["status"],
        len(wikidata["items"]),
    )

    def key(d: dict) -> str:
        return d["id"]

    return {
        "schema": 1,
        "slug": slug,
        "code": code,
        "names": {"fi": muni["name_fi"], "sv": muni.get("name_sv") or muni["name_fi"]},
        "landscape": entry.get("landscape"),
        "crs": "EPSG:3067",
        "origin": list(origin),
        "frame": [round(v) for v in muni_frame.bounds],
        "municipality_bounds": [round(v, 5) for v in bounds],
        "detail": [round(v) for v in detail_bounds],
        "boundary": geo.path_data([boundary], origin) if boundary is not None else "",
        "layers": layers,
        "ferry_lines": [[[round(x), round(y)] for x, y, *_ in ln.coords] for ln in ferry_lines],
        "water_spots": water_spots,
        "candidates": sorted(c.candidates, key=key),
        "dining": sorted(c.dining, key=key),
        "places": sorted(c.places, key=key),
        "lipas": lipas,
        "kirkanta": kirkanta,
        "wikidata": wikidata,
        "osm_source": cfg["sources"]["osm_pbf"],
        "extract_date": extract_date(pbf),
    }


def main(argv: list[str]) -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
    download_only = "--download-only" in argv
    argv = [a for a in argv if not a.startswith("--")]
    cfg = yaml.safe_load((ROOT / "config" / "overworld.yaml").read_text(encoding="utf-8"))
    munis = yaml.safe_load((ROOT / "config" / "municipalities.yaml").read_text(encoding="utf-8"))[
        "municipalities"
    ]
    slugs = argv or list(cfg["municipalities"])
    hosts = {urlsplit(u).netloc for u in cfg["sources"].values()}
    CACHE.mkdir(parents=True, exist_ok=True)
    project = load_project()
    with PoliteClient(
        project.user_agent + " overworld-maps",
        allowed_hosts=hosts,
        robots_exceptions=project.robots_exceptions,
    ) as client:
        pbf = CACHE / "finland-latest.osm.pbf"
        if not pbf.exists():
            size = client.download(cfg["sources"]["osm_pbf"], pbf)
            log.info("downloaded %s: %d MB", pbf.name, size >> 20)
        if download_only:
            return
        admin = admin_boundaries(pbf)
        wanted = {cfg["municipalities"][s]["code"]: munis[s]["name_fi"] for s in slugs}
        found = municipality_bounds(admin, wanted)
        for slug in slugs:
            entry = cfg["municipalities"][slug]
            bounds = found.get(entry["code"])
            if not bounds:
                log.error(
                    "%s: no admin_level=8 boundary with ref=%s or name=%s",
                    slug,
                    entry["code"],
                    munis[slug]["name_fi"],
                )
                continue
            data = build_source(slug, entry, munis[slug], bounds, pbf, client, cfg)
            path = OUT / f"{slug}.json"
            path.parent.mkdir(parents=True, exist_ok=True)
            jsonio.write(path, data)
            log.info("%s: %s, %d KB", slug, path.relative_to(ROOT), path.stat().st_size >> 10)


if __name__ == "__main__":
    main(sys.argv[1:])

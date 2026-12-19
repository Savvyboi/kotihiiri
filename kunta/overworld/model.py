"""From a municipality's cut sources to the overworld map file the site draws.

Pure Python (no geometry libraries): categories, de-duplication, ranking and zoom tiers, dining
clusters (DBSCAN, then avenue or quarter by elongation), camera framing, tier-1 overlap nudging and
ambient boats. Input is data/overworld/src/{slug}.json (scripts/overworld/fetch_sources.py), output
site/src/data/overworld/{slug}.json (docs/overworld-architecture.md, "Data contract"). Same input
gives byte-identical output (PLAN.md §2.2 rule 10).
"""

from __future__ import annotations

import math
import re
from collections import Counter
from collections.abc import Iterable

SCHEMA_VERSION = 1

# Category -> (filter group, sprite archetype, animation preset, base score)
CATEGORIES: dict[str, tuple[str, str, str, float]] = {
    "town_hall": ("civic", "townhall", "flag_and_windows", 100),
    "library": ("library", "library", "lamp_glow", 40),
    "pool": ("pool", "pool_indoor", "steam_and_ripple", 35),
    "church": ("heritage", "church_stone", "bird_and_pennant", 18),
    "castle": ("heritage", "castle", "bird_and_pennant", 40),
    "museum": ("heritage", "museum", "banner_sway", 15),
    "landmark": ("heritage", "tower", "banner_sway", 15),
    "culture": ("heritage", "theatre", "lamp_glow", 12),
    "market": ("civic", "market", "lanterns", 14),
    "station": ("heritage", "station", "clock", 14),
}
GROUPS = ("civic", "library", "pool", "heritage", "dining")

TIER1_MIN, TIER1_MAX = 8, 16
TIER2_MAX = 36
TIER3_MAX = 60

TOWN_HALL_WORDS = (
    "kaupungintalo",
    "kunnantalo",
    "valtuusto",
    "stadshus",
    "kommunalhus",
    "raatihuone",
    "city hall",
)
MAIN_LIBRARY_WORDS = (
    "pääkirjasto",
    "keskustakirjasto",
    "huvudbibliotek",
    "oodi",
    "metso",
    "kaupunginkirjasto",
)
GENERIC_WORDS = {
    "kaupungintalo",
    "kunnantalo",
    "virastotalo",
    "kirjasto",
    "pääkirjasto",
    "keskustakirjasto",
    "uimahalli",
    "maauimala",
    "uimala",
    "museo",
    "taidemuseo",
    "kirkko",
    "tuomiokirkko",
    "kappeli",
    "linna",
    "teatteri",
    "rautatieasema",
    "asema",
    "tori",
    "kauppahalli",
    "kylpylä",
    "talo",
    "kaupunginkirjasto",
    "kaupunginmuseo",
    "stadshus",
    "bibliotek",
    "simhall",
    "museum",
    "kyrka",
    "domkyrka",
    "the",
    "and",
    "och",
    "ja",
}
CHURCH_WORDS = ("kirkko", "kyrka", "katedraali", "kappeli", "kapell", "church", "temppeli")
POOL_WORDS = ["uimahalli", "maauimala", "uimala", "simhall"]
LIBRARY_WORDS = ["kirjasto", "bibliotek"]

LIPAS_OUTDOOR = {3210}
LIPAS_SPA = {3130}


# ---------------------------------------------------------------------------------------------- names


def _names(tags: dict, wd: dict | None) -> dict[str, str]:
    fi = tags.get("name:fi") or tags.get("name") or (wd or {}).get("fi") or ""
    sv = tags.get("name:sv") or (wd or {}).get("sv") or fi
    en = tags.get("name:en") or (wd or {}).get("en") or fi
    return {"fi": fi, "sv": sv, "en": en}


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s.casefold()).strip()


def keywords(name: str, city_names: Iterable[str]) -> list[str]:
    """Distinctive words of a landmark's name to find it in agenda titles ("Oodi", "Yrjönkadun")."""
    stop = set(GENERIC_WORDS)
    for c in city_names:
        c = c.casefold()
        stop |= {c, c + "n", c[:-1] + "en" if c.endswith("i") else c, c + "in"}
    words = []
    for w in re.findall(r"[\wÅÄÖåäö-]+", name):
        lw = w.casefold()
        if len(lw) >= 4 and lw not in stop and not lw.isdigit() and lw not in words:
            words.append(w)
    return words[:3]


# ---------------------------------------------------------------------------------------------- categories


def category(tags: dict) -> str | None:
    a, lei, tour, hist = (tags.get(k) for k in ("amenity", "leisure", "tourism", "historic"))
    b = tags.get("building")
    if a == "townhall":
        return "town_hall"
    if a == "library":
        return "library"
    if (
        a == "public_bath"
        or lei in ("water_park", "swimming_pool")
        or (lei == "sports_centre" and "swimming" in (tags.get("sport") or ""))
    ):
        return "pool"
    name = _norm(tags.get("name", ""))
    if hist in ("castle", "fort") and tags.get("name"):
        return "castle"
    if a == "place_of_worship" or hist == "church" or b in ("cathedral", "church"):
        # Congregations meeting in ordinary buildings (rauhanyhdistys, helluntaiseurakunta) are not
        # church landmarks.
        return "church" if any(w in name for w in CHURCH_WORDS) else None
    if lei == "park" or (tags.get("place") == "square" and "tori" not in name):
        return None
    if tags.get("place") == "square" or "kauppatori" in name:
        return "market"
    if tour in ("museum", "gallery"):
        return "museum"
    if a == "marketplace":
        return "market"
    if a in ("theatre", "concert_hall", "arts_centre"):
        return "culture"
    if tags.get("railway") == "station" or b == "train_station":
        return "station"
    if (
        tour in ("attraction", "artwork", "zoo", "theme_park", "aquarium")
        or hist
        or tags.get("man_made")
        or lei == "stadium"
    ):
        return "landmark"
    return None


def pool_sprite(tags: dict, lipas_type: int | None) -> str:
    if lipas_type in LIPAS_OUTDOOR or (
        tags.get("leisure") == "swimming_pool" and tags.get("covered") != "yes"
    ):
        return "pool_outdoor"
    if tags.get("amenity") == "public_bath" or lipas_type in LIPAS_SPA:
        return "sauna"
    return "pool_indoor"


def church_sprite(tags: dict) -> str:
    name = _norm(tags.get("name", ""))
    if tags.get("denomination") == "orthodox" or "ortodoks" in name or "uspenski" in name:
        return "church_onion"
    if (tags.get("building:architecture") or "") in ("modern", "functionalism", "modernism"):
        return "church_modern"
    return "church_stone"


def landmark_sprite(tags: dict) -> str:
    if tags.get("man_made") in ("tower", "water_tower"):
        return "tower"
    if tags.get("man_made") == "lighthouse":
        return "lighthouse"
    if tags.get("historic") == "ship":
        return "ship"
    if tags.get("leisure") == "stadium":
        return "stadium"
    if tags.get("historic") in ("monument", "memorial"):
        return "monument"
    if tags.get("tourism") in ("zoo", "theme_park", "aquarium"):
        return "pavilion"
    if tags.get("historic") == "manor":
        return "manor"
    return "pavilion"


def museum_sprite(tags: dict) -> str:
    n = _norm(tags.get("name", ""))
    if tags.get("tourism") == "gallery" or "taide" in n or "art" in n or tags.get("museum") == "art":
        return "museum_art"
    if tags.get("museum") == "open_air" or "ulkomuseo" in n:
        return "museum_openair"
    if tags.get("historic") or tags.get("building") in ("industrial", "warehouse") or "tehdas" in n:
        return "museum_brick"
    return "museum"


# ---------------------------------------------------------------------------------------------- geometry


def dist(a: Iterable[float], b: Iterable[float]) -> float:
    (ax, ay), (bx, by) = a, b
    return math.hypot(ax - bx, ay - by)


def dbscan(points: list[tuple[float, float]], eps: float, min_samples: int) -> list[int]:
    """Labels per point (-1 = noise). Grid-bucketed neighbour search; deterministic order."""
    cell = eps
    grid: dict[tuple[int, int], list[int]] = {}
    for i, (x, y) in enumerate(points):
        grid.setdefault((int(x // cell), int(y // cell)), []).append(i)

    def neighbours(i: int) -> list[int]:
        x, y = points[i]
        cx, cy = int(x // cell), int(y // cell)
        out = []
        for gx in (cx - 1, cx, cx + 1):
            for gy in (cy - 1, cy, cy + 1):
                for j in grid.get((gx, gy), ()):
                    if dist(points[i], points[j]) <= eps:
                        out.append(j)
        return out

    labels = [-2] * len(points)  # -2 unvisited
    cluster = -1
    for i in range(len(points)):
        if labels[i] != -2:
            continue
        nb = neighbours(i)
        if len(nb) < min_samples:
            labels[i] = -1
            continue
        cluster += 1
        labels[i] = cluster
        queue = [j for j in nb if j != i]
        while queue:
            j = queue.pop(0)
            if labels[j] == -1:
                labels[j] = cluster
            if labels[j] != -2:
                continue
            labels[j] = cluster
            nb2 = neighbours(j)
            if len(nb2) >= min_samples:
                queue.extend(nb2)
    return labels


def pca(points: list[tuple[float, float]]) -> tuple[tuple[float, float], tuple[float, float], float, float]:
    """Centroid, unit major axis, and standard deviations along the major and minor axes."""
    n = len(points)
    mx = sum(p[0] for p in points) / n
    my = sum(p[1] for p in points) / n
    sxx = sum((p[0] - mx) ** 2 for p in points) / n
    syy = sum((p[1] - my) ** 2 for p in points) / n
    sxy = sum((p[0] - mx) * (p[1] - my) for p in points) / n
    tr, det = sxx + syy, sxx * syy - sxy * sxy
    disc = math.sqrt(max(0.0, tr * tr / 4 - det))
    l1, l2 = tr / 2 + disc, max(0.0, tr / 2 - disc)
    if abs(sxy) > 1e-9:
        vx, vy = l1 - syy, sxy
    else:
        vx, vy = (1.0, 0.0) if sxx >= syy else (0.0, 1.0)
    norm = math.hypot(vx, vy)
    return (mx, my), (vx / norm, vy / norm), math.sqrt(l1), math.sqrt(l2)


def convex_hull(points: list[tuple[float, float]]) -> list[tuple[float, float]]:
    pts = sorted(set(points))
    if len(pts) < 3:
        return pts

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    lower: list = []
    for p in pts:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], p) <= 0:
            lower.pop()
        lower.append(p)
    upper: list = []
    for p in reversed(pts):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], p) <= 0:
            upper.pop()
        upper.append(p)
    return lower[:-1] + upper[:-1]


def inflate(hull: list[tuple[float, float]], by: float) -> list[tuple[float, float]]:
    """Push each hull vertex outward from the centroid by `by` metres, then Chaikin-smooth twice."""
    cx = sum(p[0] for p in hull) / len(hull)
    cy = sum(p[1] for p in hull) / len(hull)
    pts = []
    for x, y in hull:
        d = math.hypot(x - cx, y - cy) or 1
        pts.append((x + (x - cx) / d * by, y + (y - cy) / d * by))
    for _ in range(2):
        nxt = []
        for i, a in enumerate(pts):
            b = pts[(i + 1) % len(pts)]
            nxt.append((0.75 * a[0] + 0.25 * b[0], 0.75 * a[1] + 0.25 * b[1]))
            nxt.append((0.25 * a[0] + 0.75 * b[0], 0.25 * a[1] + 0.75 * b[1]))
        pts = nxt
    return pts


# ---------------------------------------------------------------------------------------------- dining


def dining_zones(dining: list[dict], places: list[dict], min_samples: int, eps: float = 120) -> list[dict]:
    pts = [(float(d["xy"][0]), float(d["xy"][1])) for d in dining]
    zones: list[dict] = []

    def split(idx: list[int], eps_: float, min_s: int, depth: int) -> None:
        labels = dbscan([pts[i] for i in idx], eps_, min_s)
        groups: dict[int, list[int]] = {}
        for k, lab in zip(idx, labels, strict=True):
            if lab >= 0:
                groups.setdefault(lab, []).append(k)
        for members in groups.values():
            sub = [pts[i] for i in members]
            (_, _), _, s1, _ = pca(sub)
            if s1 > 330 and depth < 3:  # a blob over ~1.3 km long: look for denser strips inside it
                split(members, eps_ * 0.7, min_s + 3, depth + 1)
                continue
            if len(members) >= max(min_samples, 8):
                zones.append(_zone([dining[i] for i in members], sub, places))

    split(list(range(len(pts))), eps, min_samples, 0)
    zones.sort(key=lambda z: (-z["count"], z["id"]))
    return zones


def _zone(members: list[dict], pts: list[tuple[float, float]], places: list[dict]) -> dict:
    (cx, cy), (ux, uy), s1, s2 = pca(pts)
    counts = Counter(m["kind"] for m in members)
    stats = {
        "restaurants": counts["restaurant"],
        "bars": counts["bar"] + counts["pub"] + counts["nightclub"] + counts["biergarten"],
        "cafes": counts["cafe"],
    }
    streets = Counter(m["street"] for m in members if m["street"])
    top_street, top_n = streets.most_common(1)[0] if streets else ("", 0)
    elongated = s1 / max(s2, 15) > 2.2
    near = sorted(
        (p for p in places if p["place"] in ("neighbourhood", "quarter", "suburb")),
        key=lambda p: (dist(p["xy"], (cx, cy)), p["id"]),
    )
    area_name = near[0]["names"] if near and dist(near[0]["xy"], (cx, cy)) < 900 else None
    if elongated and top_street and top_n >= 0.35 * len(members):
        kind, geometry_type = "dining_avenue", "avenue"
        proj = sorted((x - cx) * ux + (y - cy) * uy for x, y in pts)
        lo, hi = proj[int(0.05 * (len(proj) - 1))], proj[int(0.95 * (len(proj) - 1))]
        geom = [[round(cx + ux * lo), round(cy + uy * lo)], [round(cx + ux * hi), round(cy + uy * hi)]]
        names = {"fi": top_street, "sv": top_street, "en": top_street}
    else:
        kind, geometry_type = "dining_quarter", "polygon"
        hull = convex_hull(pts)
        ring = (
            inflate(hull, 45)
            if len(hull) >= 3
            else [(cx - 60, cy - 60), (cx + 60, cy - 60), (cx + 60, cy + 60), (cx - 60, cy + 60)]
        )
        geom = [[round(x), round(y)] for x, y in ring]
        if area_name:
            names = {
                "fi": area_name.get("name:fi") or area_name["name"],
                "sv": area_name.get("name:sv") or area_name["name"],
                "en": area_name.get("name:en") or area_name.get("name:fi") or area_name["name"],
            }
        elif top_street:
            names = {"fi": top_street, "sv": top_street, "en": top_street}
        else:
            names = {"fi": "", "sv": "", "en": ""}
    named = sorted((m for m in members if m["name"]), key=lambda m: (dist(m["xy"], (cx, cy)), m["name"]))
    highlights: list[str] = []
    for m in named:
        if m["name"] not in highlights:
            highlights.append(m["name"])
        if len(highlights) == 5:
            break
    zid = "zone:dining:" + (
        re.sub(r"[^a-z0-9]+", "-", _norm(names["fi"]).translate(str.maketrans("äöå", "aoa"))).strip("-")
        or f"{round(cx)}-{round(cy)}"
    )
    return {
        "id": zid,
        "kind": kind,
        "geometryType": geometry_type,
        "xy": geom,
        "labelXY": [round(cx), round(cy)],
        "name": names,
        "street": top_street,
        "stats": stats,
        "count": len(members),
        "highlights": highlights,
    }


# ---------------------------------------------------------------------------------------------- landmarks


def _match(points: list[dict], xy: list[int], max_d: float) -> dict | None:
    best = min(points, key=lambda p: (dist(p["xy"], xy), str(p.get("id"))), default=None)
    return best if best and dist(best["xy"], xy) <= max_d else None


BESPOKE_BONUS = 45  # a landmark with its own drawing (site/src/data/overworld-landmarks.json) is a hero


def landmarks(src: dict, to_xy, bespoke: list[str] | None = None) -> list[dict]:
    """Landmark candidates -> categorized, merged with LIPAS and Kirkanta, de-duplicated, scored."""
    wd = (src.get("wikidata") or {}).get("items") or {}
    city_names = list(src["names"].values())
    lipas = [
        {**it, "xy": [round(v) for v in to_xy(*it["lonlat"])]}
        for it in (src.get("lipas") or {}).get("items", [])
    ]
    kirkanta = [
        {**it, "xy": [round(v) for v in to_xy(*it["lonlat"])]}
        for it in (src.get("kirkanta") or {}).get("items", [])
    ]
    out: list[dict] = []
    for c in src["candidates"]:
        tags = c["tags"]
        cat = category(tags)
        if not cat or not (tags.get("name") or tags.get("name:fi")):
            continue
        q = tags.get("wikidata", "")
        w = wd.get(q)
        names = _names(tags, w)
        sitelinks = (w or {}).get("sitelinks", 0)
        group, sprite, preset, base = CATEGORIES[cat]
        lipas_hit = _match(lipas, c["xy"], 120) if cat == "pool" else None
        kirk_hit = _match(kirkanta, c["xy"], 120) if cat == "library" else None
        if cat == "pool":
            sprite = pool_sprite(tags, (lipas_hit or {}).get("type_code"))
            if sprite == "pool_outdoor":
                preset = "splash"
        elif cat == "church":
            sprite = church_sprite(tags)
        elif cat == "landmark":
            sprite = landmark_sprite(tags)
        elif cat == "museum":
            sprite = museum_sprite(tags)
        # Wikidata sitelinks when the query service answered; otherwise whether OSM links the place
        # to Wikidata and Wikipedia at all (query.wikidata.org's robots.txt refuses bots).
        fame = 9 * math.log1p(sitelinks) if sitelinks else 10 * bool(q) + 8 * bool(tags.get("wikipedia"))
        fame += 14 * (tags.get("tourism") == "attraction") + 6 * bool(tags.get("heritage"))
        year = re.match(r"\d{4}", tags.get("start_date") or "")
        if year:
            fame += 10 if int(year.group()) < 1800 else 6 if int(year.group()) < 1900 else 0
        score = base + fame + 2.5 * math.log1p(c["area"] / 100)
        lname = _norm(names["fi"])
        if cat == "town_hall" and any(wd_ in lname for wd_ in TOWN_HALL_WORDS):
            score += 60
        if cat == "library":
            flags = (kirk_hit or {}).get("flags") or {}
            if any(wd_ in lname for wd_ in MAIN_LIBRARY_WORDS) or any(
                v for k, v in flags.items() if "main" in k.casefold()
            ):
                score += 45
        if cat == "pool" and (lipas_hit or sprite == "pool_indoor"):
            score += 8
        if any(re.search(rx, names["fi"], re.IGNORECASE) for rx in bespoke or ()):
            score += BESPOKE_BONUS
        if cat in ("museum", "culture", "landmark", "church", "castle") and not q:
            score -= 30  # without a Wikidata link a heritage place is rarely a hero landmark
        out.append(
            {
                "id": "osm:" + c["id"],
                "category": cat,
                "group": group,
                "sprite": sprite,
                "fallbackSprite": sprite,
                "animationPreset": preset,
                "xy": c["xy"],
                "name": names,
                "wikidata": q or None,
                "website": tags.get("website")
                or tags.get("contact:website")
                or (lipas_hit or {}).get("www")
                or None,
                "sources": sorted(
                    {"osm"} | ({"lipas"} if lipas_hit else set()) | ({"kirjastot.fi"} if kirk_hit else set())
                ),
                "keywords": keywords(names["fi"], city_names),
                "score": round(score, 2),
            }
        )
    # LIPAS pools and Kirkanta libraries OSM does not have.
    for it, cat in [(i, "pool") for i in lipas] + [(i, "library") for i in kirkanta]:
        if any(p["category"] == cat and dist(p["xy"], it["xy"]) <= 120 for p in out):
            continue
        if not it.get("name"):
            continue
        group, sprite, preset, base = CATEGORIES[cat]
        if cat == "pool":
            sprite = pool_sprite({}, it.get("type_code"))
        src_name = "lipas" if cat == "pool" else "kirjastot.fi"
        names = {
            "fi": it["name"],
            "sv": it.get("name_sv") or it["name"],
            "en": it.get("name_en") or it["name"],
        }
        lname = _norm(it["name"])
        score = base + (45 if cat == "library" and any(w_ in lname for w_ in MAIN_LIBRARY_WORDS) else 0)
        out.append(
            {
                "id": f"{src_name}:{it.get('lipas_id') or it.get('kirkanta_id')}",
                "category": cat,
                "group": group,
                "sprite": sprite,
                "fallbackSprite": sprite,
                "animationPreset": "splash" if sprite == "pool_outdoor" else preset,
                "xy": it["xy"],
                "name": names,
                "wikidata": None,
                "website": it.get("www"),
                "sources": [src_name],
                "keywords": keywords(it["name"], city_names),
                "score": round(score, 2),
            }
        )
    return dedupe(out)


def dedupe(pois: list[dict]) -> list[dict]:
    """Same place tagged twice (a node inside its building, a church and its tower): keep the best."""
    pois = sorted(pois, key=lambda p: (-p["score"], p["id"]))
    kept: list[dict] = []
    for p in pois:
        dup = False
        for k in kept:
            d = dist(p["xy"], k["xy"])
            same_name = _norm(p["name"]["fi"]) == _norm(k["name"]["fi"])
            if (
                (same_name and d < 250)
                or (p["category"] == k["category"] and d < 60)
                or (p["wikidata"] and p["wikidata"] == k["wikidata"])
            ):
                dup = True
                break
        if not dup:
            kept.append(p)
    return kept


DECLUTTER_M = 210  # tier-1 icons closer than this compete; the lower-ranked one waits for zoom (tier 2)


def assign_tiers(pois: list[dict], detail: list[int], zones: list[dict]) -> None:
    """Tier 1: the town hall, main library, top pools and heritage icons, plus up to three dining
    zones, 8–16 in all and at least DECLUTTER_M apart (theme-park maps leave air around their hero
    buildings); tier 2: medium zoom; tier 3: close zoom. Outside the detail box: tier 3 at most."""
    x0, y0, x1, y1 = detail

    def inside(xy) -> bool:
        return x0 <= xy[0] <= x1 and y0 <= xy[1] <= y1

    ranked = sorted(pois, key=lambda p: (-p["score"], p["id"]))
    by_cat: dict[str, list[dict]] = {}
    for p in ranked:
        by_cat.setdefault(p["category"], []).append(p)
    quota = {
        "town_hall": 1, "library": 1, "pool": 2, "castle": 2, "church": 2, "museum": 3,
        "landmark": 2, "culture": 1, "market": 1, "station": 1,
    }  # fmt: skip
    wanted = [p for cat, n in quota.items() for p in [q for q in by_cat.get(cat, []) if inside(q["xy"])][:n]]
    wanted.sort(key=lambda p: (-(p["score"] + (1000 if p["category"] == "town_hall" else 0)), p["id"]))
    spots: list[list[int]] = []
    tier1: list[dict] = []

    def free(xy) -> bool:
        return all(dist(xy, q) >= DECLUTTER_M for q in spots)

    zone_budget = min(3, len(zones))
    for p in wanted:
        if len(tier1) >= TIER1_MAX - zone_budget:
            break
        if p["category"] == "town_hall" or free(p["xy"]):
            tier1.append(p)
            spots.append(p["xy"])
    zones1 = []
    for z in zones:
        if len(zones1) < zone_budget and free(z["labelXY"]):
            zones1.append(z["id"])
            spots.append(z["labelXY"])
    if len(tier1) + len(zones1) < TIER1_MIN:
        for p in ranked:
            if len(tier1) + len(zones1) >= TIER1_MIN:
                break
            if p not in tier1 and inside(p["xy"]) and free(p["xy"]):
                tier1.append(p)
                spots.append(p["xy"])
    ids1 = {p["id"] for p in tier1}
    rest = [p for p in ranked if p["id"] not in ids1]
    tier2 = [p for p in rest if inside(p["xy"])][:TIER2_MAX]
    ids2 = {p["id"] for p in tier2}
    ids3 = {p["id"] for p in [q for q in rest if q["id"] not in ids2][:TIER3_MAX]}
    for p in pois:
        p["tier"] = 1 if p["id"] in ids1 else 2 if p["id"] in ids2 else 3 if p["id"] in ids3 else 0
    for z in zones:
        z["tier"] = 1 if z["id"] in zones1 else 2


def camera(tier1: list[dict], zones: list[dict], detail: list[int], center: list[float] | None) -> dict:
    """The default view: tier-1 landmarks and zones (dropping far outliers), padded 18%, at least
    2.6 × 1.7 km, aspect 16:10, inside the detail box."""
    pts = [p["xy"] for p in tier1] + [z["labelXY"] for z in zones if z["tier"] == 1]
    hall = next((p["xy"] for p in tier1 if p["category"] == "town_hall"), None)
    anchor = (
        center or hall or (pts and [sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)])
    )
    if pts and anchor:
        dists = sorted(dist(p, anchor) for p in pts)
        cut = max(1800.0, dists[int(0.8 * (len(dists) - 1))] * 1.15)
        pts = [p for p in pts if dist(p, anchor) <= cut]
    if not pts:
        x0, y0, x1, y1 = detail
        pts = [[(x0 + x1) / 2, (y0 + y1) / 2]]
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    w = max((max(xs) - min(xs)) * 1.36, 2600)
    h = max((max(ys) - min(ys)) * 1.36, 1700)
    aspect = 1.6
    if w / h < aspect:
        w = h * aspect
    else:
        h = w / aspect
    dx0, dy0, dx1, dy1 = detail
    w, h = min(w, dx1 - dx0), min(h, dy1 - dy0)
    cx = min(max(cx, dx0 + w / 2), dx1 - w / 2)
    cy = min(max(cy, dy0 + h / 2), dy1 - h / 2)
    return {"core": [round(cx - w / 2), round(cy - h / 2), round(cx + w / 2), round(cy + h / 2)]}


def nudge(tier1: list[dict], min_sep: float, max_offset: float, rounds: int = 60) -> None:
    """Spread tier-1 icons that would overlap at the default view; each moves at most `max_offset` m
    from its true place (the site draws a short leader line to the true place)."""
    pos = {p["id"]: [float(p["xy"][0]), float(p["xy"][1])] for p in tier1}
    order = sorted(pos)
    for _ in range(rounds):
        moved = False
        for i, a in enumerate(order):
            for b in order[i + 1 :]:
                pa, pb = pos[a], pos[b]
                dx, dy = pb[0] - pa[0], pb[1] - pa[1]
                d = math.hypot(dx, dy)
                if d >= min_sep:
                    continue
                if d < 1e-6:
                    dx, dy, d = 1.0, 0.0, 1.0
                push = (min_sep - d) / 2 * 0.5
                ux, uy = dx / d, dy / d
                pa[0] -= ux * push
                pa[1] -= uy * push
                pb[0] += ux * push
                pb[1] += uy * push
                moved = True
        for p in tier1:
            q = pos[p["id"]]
            ox, oy = q[0] - p["xy"][0], q[1] - p["xy"][1]
            d = math.hypot(ox, oy)
            if d > max_offset:
                q[0] = p["xy"][0] + ox / d * max_offset
                q[1] = p["xy"][1] + oy / d * max_offset
        if not moved:
            break
    for p in tier1:
        p["displayXY"] = [round(pos[p["id"]][0]), round(pos[p["id"]][1])]


def ambient(src: dict, core: list[int]) -> list[dict]:
    """Up to two boats: ferry routes crossing the default view, else boats on open water spots."""
    x0, y0, x1, y1 = core
    out: list[dict] = []
    lines = []
    for ln in src.get("ferry_lines", []):
        inside = [p for p in ln if x0 <= p[0] <= x1 and y0 <= p[1] <= y1]
        if len(inside) >= 2:
            lines.append(inside)
    lines.sort(key=lambda ln: (-sum(dist(a, b) for a, b in zip(ln, ln[1:], strict=False)), ln[0]))
    for i, ln in enumerate(lines[:2]):
        out.append({"id": f"ambient:ferry:{i}", "kind": "ferry", "path": ln})
    spots = [p for p in src.get("water_spots", []) if x0 <= p[0] <= x1 and y0 <= p[1] <= y1]
    for i, p in enumerate(spots[: max(0, 2 - len(out))]):
        out.append({"id": f"ambient:boat:{i}", "kind": "sailboat", "path": [p]})
    return out


def labels(places: list[dict], core: list[int], detail: list[int]) -> list[dict]:
    """District and island names for the map, biggest first, at most 40."""
    rank = {"suburb": 0, "quarter": 1, "island": 2, "neighbourhood": 3}
    x0, y0, x1, y1 = detail
    out = []
    for p in sorted(places, key=lambda p: (rank.get(p["place"], 9), -p.get("area", 0), p["id"])):
        if p["place"] not in rank or not (x0 <= p["xy"][0] <= x1 and y0 <= p["xy"][1] <= y1):
            continue
        if p["place"] == "island" and p.get("area", 0) < 40000:
            continue
        if any(dist(p["xy"], q["xy"]) < 450 for q in out):
            continue
        n = p["names"]
        out.append(
            {
                "kind": p["place"],
                "xy": p["xy"],
                "name": {
                    "fi": n.get("name:fi") or n["name"],
                    "sv": n.get("name:sv") or n["name"],
                    "en": n.get("name:en") or n.get("name:fi") or n["name"],
                },
            }
        )
        if len(out) == 40:
            break
    return out


def _in_box(xy, box) -> bool:
    return box[0] <= xy[0] <= box[2] and box[1] <= xy[1] <= box[3]


def parse_path(d: str) -> list[list[tuple[float, float]]]:
    """Rings of an SVG path written by kunta.overworld.geo.path_data ("M x y l dx dy … z")."""
    rings = []
    for part in re.findall(r"M[^M]*", d):
        nums = [float(n) for n in re.findall(r"-?\d+(?:\.\d+)?", part)]
        if len(nums) < 6:
            continue
        x, y = nums[0], nums[1]
        ring = [(x, y)]
        for i in range(2, len(nums) - 1, 2):
            x += nums[i]
            y += nums[i + 1]
            ring.append((x, y))
        rings.append(ring)
    return rings


def boundary_test(d: str, origin: list[int]):
    """A function telling whether an EPSG:3067 point lies inside the municipality (even-odd over the
    boundary's rings). Without a boundary every point is inside."""
    rings = parse_path(d)
    if not rings:
        return lambda xy: True
    ox, oy = origin

    def inside(xy) -> bool:
        px, py = xy[0] - ox, oy - xy[1]
        hit = False
        for ring in rings:
            for (ax, ay), (bx, by) in zip(ring, ring[1:] + ring[:1], strict=True):
                if (ay > py) != (by > py) and px < (bx - ax) * (py - ay) / (by - ay) + ax:
                    hit = not hit
        return hit

    return inside


def unique_zone_names(zones: list[dict]) -> list[dict]:
    """Two zones in one neighbourhood: the smaller is named after its main street, and ids stay unique."""
    seen: set[str] = set()
    out = []
    for z in zones:
        if z["name"]["fi"] in seen and z["street"]:
            z["name"] = {"fi": z["street"], "sv": z["street"], "en": z["street"]}
        if z["name"]["fi"] in seen:
            continue
        seen.add(z["name"]["fi"])
        while z["id"] in {o["id"] for o in out}:
            z["id"] += "-2"
        out.append(z)
    return out


def build(
    src: dict,
    to_xy,
    to_lonlat,
    generated_at: str,
    entry: dict | None = None,
    bespoke: list[str] | None = None,
) -> dict:
    entry = entry or {}
    min_samples = 6
    detail = src["detail"]
    inside_muni = boundary_test(src.get("boundary", ""), src["origin"])
    pois = [p for p in landmarks(src, to_xy, bespoke) if inside_muni(p["xy"])]
    dining = [d for d in src.get("dining", []) if inside_muni(d["xy"]) and _in_box(d["xy"], detail)]
    zones = unique_zone_names(dining_zones(dining, src.get("places", []), min_samples))[:6]
    assign_tiers(pois, detail, zones)
    pois = [p for p in pois if p["tier"]]
    tier1 = [p for p in pois if p["tier"] == 1]
    center = [round(v) for v in to_xy(*entry["core_center"])] if entry.get("core_center") else None
    cam = camera(tier1, zones, detail, center)
    nudge(tier1, min_sep=210, max_offset=120)
    for p in pois:
        p.setdefault("displayXY", p["xy"])
        p["coords"] = list(to_lonlat(*p["xy"]))
        p["civicQuery"] = civic_query(p)
        del p["score"]
    for z in zones:
        z["animationPreset"] = "twinkling_lanterns"
        z["civicQuery"] = {"bodyKinds": [], "keywords": [z["street"]] if z["street"] else []}
    pois.sort(key=lambda p: (p["tier"], p["category"], p["id"]))
    core = cam["core"]
    return {
        "schemaVersion": SCHEMA_VERSION,
        "municipalityCode": src["code"],
        "slug": src["slug"],
        "landscape": src.get("landscape"),
        "generatedAt": generated_at,
        "crs": "EPSG:3067",
        "origin": src["origin"],
        "camera": {
            "core": core,
            "detail": detail,
            "frame": src["frame"],
            "coreBounds": [list(to_lonlat(core[0], core[1])), list(to_lonlat(core[2], core[3]))],
            "defaultPitch": 38,
        },
        "boundary": src["boundary"],
        "layers": src["layers"],
        "labels": labels(src.get("places", []), core, detail),
        "ambient": ambient(src, core),
        "pois": pois,
        "zones": zones,
        # OpenStreetMap first; Wikidata only when its data (labels, sitelinks) was used.
        "attribution": ["osm"]
        + sorted({s for p in pois for s in p["sources"]} - {"osm"})
        + (
            ["wikidata"]
            if (src.get("wikidata") or {}).get("status") == "ok" and any(p["wikidata"] for p in pois)
            else []
        ),
    }


def civic_query(p: dict) -> dict:
    cat = p["category"]
    kw = list(p["keywords"])
    if cat == "town_hall":
        return {"bodyKinds": ["council", "board"], "keywords": []}
    if cat == "library":
        return {"bodyKinds": [], "keywords": kw, "topic": LIBRARY_WORDS}
    if cat == "pool":
        return {"bodyKinds": [], "keywords": kw, "topic": POOL_WORDS}
    return {"bodyKinds": [], "keywords": kw}

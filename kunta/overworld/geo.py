"""Geometry for the overworld maps: projection, sea polygons, generalization, path encoding.

All map geometry is planar ETRS-TM35FIN (EPSG:3067) metres. Paths are written relative to an
origin (west, north) with y pointing down, so they are SVG path data in metres; the site scales
and tilts them. Coordinates are rounded to whole metres before differences are taken, so relative
moves never drift (same scheme as kunta/mapdata.py).
"""

from __future__ import annotations

import math
import re
from collections.abc import Iterable

import numpy as np
import shapely
from pyproj import Transformer
from shapely.geometry import LineString, MultiLineString, MultiPolygon, Point, Polygon, box
from shapely.ops import linemerge, polygonize, unary_union

_TO_3067 = Transformer.from_crs("EPSG:4326", "EPSG:3067", always_xy=True)
_TO_4326 = Transformer.from_crs("EPSG:3067", "EPSG:4326", always_xy=True)


def to_3067(geom):
    def f(a: np.ndarray) -> np.ndarray:
        x, y = _TO_3067.transform(a[:, 0], a[:, 1])
        return np.column_stack([x, y])

    return shapely.transform(geom, f)


def lonlat_to_xy(lon: float, lat: float) -> tuple[float, float]:
    return _TO_3067.transform(lon, lat)


def xy_to_lonlat(x: float, y: float) -> tuple[float, float]:
    lon, lat = _TO_4326.transform(x, y)
    return round(lon, 5), round(lat, 5)


def bbox_xy(bbox_lonlat: Iterable[float]) -> tuple[float, float, float, float]:
    """(west, south, east, north) in lon/lat to the EPSG:3067 box that contains it."""
    w, s, e, n = bbox_lonlat
    pts = [lonlat_to_xy(lon, lat) for lon in (w, e) for lat in (s, n)]
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return min(xs), min(ys), max(xs), max(ys)


def polygons(geom) -> list[Polygon]:
    if geom is None or geom.is_empty:
        return []
    if isinstance(geom, Polygon):
        return [geom]
    if isinstance(geom, MultiPolygon):
        return list(geom.geoms)
    return [g for part in getattr(geom, "geoms", []) for g in polygons(part)]


def lines(geom) -> list[LineString]:
    if geom is None or geom.is_empty:
        return []
    if isinstance(geom, LineString):
        return [geom]
    if isinstance(geom, MultiLineString):
        return list(geom.geoms)
    return [g for part in getattr(geom, "geoms", []) for g in lines(part)]


def sea_from_coastline(coast: list[LineString], frame: Polygon) -> list[Polygon]:
    """Sea polygons inside `frame` from OSM natural=coastline ways (already in EPSG:3067).

    OSM draws coastline with land on the left. The coastline clipped to the frame, plus the frame's
    edge, is polygonized into faces; each face is land or sea by probes a metre to the left (land)
    and right (sea) of the coastline's segments, by majority. A frame with no coastline has no sea.
    """
    # Clip to a slightly larger box so each coastline crosses the frame's edge instead of ending on
    # it: an end that misses the edge by floating-point noise would leave land and sea as one face.
    outer = frame.buffer(25, join_style="mitre")
    clipped = [ln for c in coast for ln in lines(c.intersection(outer))]
    if not clipped:
        return []
    # directed: linemerge may otherwise reverse a line, and the direction says which side is land.
    merged = lines(linemerge(clipped, directed=True))
    noded = unary_union([*merged, frame.exterior])
    faces = list(polygonize(noded))
    if not faces:
        return []
    tree = shapely.STRtree(faces)
    # Votes are weighted by segment length, so a long mainland shore outweighs many small islands.
    votes = [0.0] * len(faces)
    for ln in merged:
        coords = list(ln.coords)
        for i in range(len(coords) - 1):
            (ax, ay), (bx, by) = coords[i][:2], coords[i + 1][:2]
            dx, dy = bx - ax, by - ay
            d = math.hypot(dx, dy)
            if d < 2:
                continue
            mx, my = (ax + bx) / 2, (ay + by) / 2
            nx, ny = -dy / d, dx / d  # left normal
            for sign, vote in ((1, -1), (-1, 1)):  # left of the line is land (-1), right is sea (+1)
                p = Point(mx + sign * nx * 0.75, my + sign * ny * 0.75)
                for idx in tree.query(p, predicate="within"):
                    votes[int(idx)] += vote * d
    return [f for f, v in zip(faces, votes, strict=True) if v > 0]


def generalize(
    geoms: list, clip: Polygon, tolerance: float, min_area: float, grow: float = 0.0
) -> list[Polygon]:
    """Union, clip, simplify and drop small pieces. `grow` > 0 merges shapes closer than 2*grow
    (buffer out and back), which turns building footprints into city blocks."""
    geoms = [g for g in geoms if g is not None and not g.is_empty]
    if not geoms:
        return []
    arr = shapely.make_valid(np.array(geoms, dtype=object))
    if grow:
        arr = shapely.buffer(arr, grow, quad_segs=2, join_style="mitre")
    merged = shapely.union_all(arr, grid_size=0.5)
    if grow:
        merged = merged.buffer(-grow, quad_segs=2, join_style="mitre")
    merged = merged.intersection(clip)
    out = []
    for p in polygons(merged.simplify(tolerance, preserve_topology=True)):
        p = Polygon(p.exterior, [r for r in p.interiors if Polygon(r).area >= min_area])
        if p.area >= min_area:
            out.append(p)
    return out


def generalize_lines(
    geoms: list, clip: Polygon, tolerance: float, min_length: float = 0.0
) -> list[LineString]:
    geoms = [g for g in geoms if g is not None and not g.is_empty]
    if not geoms:
        return []
    merged = linemerge([ln for g in geoms for ln in lines(g.intersection(clip))])
    return [
        ln.simplify(tolerance, preserve_topology=False) for ln in lines(merged) if ln.length >= min_length
    ]


def _ring_path(coords, origin: tuple[float, float], closed: bool) -> str:
    ox, oy = origin
    pts: list[tuple[int, int]] = []
    for x, y, *_ in coords:
        p = (round(x - ox), round(oy - y))
        if not pts or p != pts[-1]:
            pts.append(p)
    if closed:
        if len(pts) > 1 and pts[0] == pts[-1]:
            pts.pop()
        if len(pts) < 3:
            return ""
    elif len(pts) < 2:
        return ""
    steps = []
    prev = pts[0]
    for p in pts[1:]:
        steps.append(f"{p[0] - prev[0]} {p[1] - prev[1]}")
        prev = p
    return f"M{pts[0][0]} {pts[0][1]}l" + " ".join(steps) + ("z" if closed else "")


def path_data(geoms: Iterable, origin: tuple[float, float]) -> str:
    """One SVG path string (metres from `origin`, y down) for polygons and/or lines."""
    parts: list[str] = []
    for g in geoms:
        if isinstance(g, Polygon):
            parts.append(_ring_path(g.exterior.coords, origin, True))
            parts.extend(_ring_path(r.coords, origin, True) for r in g.interiors)
        elif isinstance(g, LineString):
            parts.append(_ring_path(g.coords, origin, False))
        else:
            parts.append(path_data(polygons(g) or lines(g), origin))
    return re.sub(r" -", "-", "".join(p for p in parts if p))


def frame(bounds: tuple[float, float, float, float]) -> Polygon:
    return box(*bounds)

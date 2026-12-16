"""Overworld map geometry: sea from coastline, path encoding, and reading an OSM extract."""

from __future__ import annotations

import pytest

pytest.importorskip("shapely")
pytest.importorskip("osmium")

from shapely.geometry import LineString, Polygon, box  # noqa: E402

from kunta.overworld import geo, osm  # noqa: E402


def test_sea_is_right_of_coastline():
    frame = box(0, 0, 100, 100)
    # Coast running north along x=50: land on the left (west), sea on the right (east).
    coast = [LineString([(50, -10), (50, 110)])]
    sea = geo.sea_from_coastline(coast, frame)
    assert len(sea) == 1
    assert sea[0].bounds == (50.0, 0.0, 100.0, 100.0)


def test_island_ring_is_land():
    frame = box(0, 0, 100, 100)
    coast = [
        LineString([(0, 50), (100, 50)]),  # mainland south of y=50 when walking east? land on left = north
        LineString(
            [(40, 20), (60, 20), (60, 30), (40, 30), (40, 20)]
        ),  # counter-clockwise island in the south
    ]
    sea = geo.sea_from_coastline(coast, frame)
    area = sum(p.area for p in sea)
    assert area == pytest.approx(100 * 50 - 20 * 10)


def test_no_coast_no_sea():
    assert geo.sea_from_coastline([], box(0, 0, 10, 10)) == []


def test_path_data_relative_and_compact():
    sq = Polygon([(10, 90), (20, 90), (20, 80), (10, 80)])
    d = geo.path_data([sq], origin=(0, 100))
    assert d.startswith("M10 10l")
    assert d.endswith("z")
    assert " -" not in d
    line = LineString([(0, 100), (5, 95)])
    assert geo.path_data([line], origin=(0, 100)) == "M0 0l5 5"


def test_generalize_merges_buildings_into_blocks():
    a = box(0, 0, 10, 10)
    b = box(12, 0, 22, 10)  # 2 m gap: one block when grown by 5
    blocks = geo.generalize([a, b], box(-50, -50, 50, 50), 0.5, 10, grow=5)
    assert len(blocks) == 1


OSM_XML = """<?xml version='1.0' encoding='UTF-8'?>
<osm version="0.6">
  <node id="1" lat="60.170" lon="24.940"/>
  <node id="2" lat="60.170" lon="24.942"/>
  <node id="3" lat="60.171" lon="24.942"/>
  <node id="4" lat="60.171" lon="24.940"/>
  <node id="5" lat="60.1705" lon="24.9410">
    <tag k="amenity" v="townhall"/><tag k="name" v="Helsingin kaupungintalo"/>
  </node>
  <node id="6" lat="60.1702" lon="24.9412"><tag k="amenity" v="cafe"/><tag k="name" v="Kahvila"/></node>
  <node id="7" lat="60.1690" lon="24.9380"/>
  <node id="8" lat="60.1690" lon="24.9450"/>
  <way id="10">
    <nd ref="1"/><nd ref="2"/><nd ref="3"/><nd ref="4"/><nd ref="1"/>
    <tag k="building" v="yes"/><tag k="tourism" v="museum"/><tag k="name" v="Museo"/>
  </way>
  <way id="11"><nd ref="7"/><nd ref="8"/><tag k="highway" v="primary"/></way>
</osm>
"""


def test_collect_reads_landmarks_layers_and_dining(tmp_path):
    p = tmp_path / "x.osm"
    p.write_text(OSM_XML, encoding="utf-8")
    detail = geo.frame(geo.bbox_xy((24.93, 60.16, 24.95, 60.18)))
    c = osm.collect(str(p), detail, "091", "Helsinki")
    kinds = {cand["tags"].get("amenity") or cand["tags"].get("tourism") for cand in c.candidates}
    assert kinds == {"townhall", "museum"}
    museum = next(cand for cand in c.candidates if cand["tags"].get("tourism") == "museum")
    assert museum["id"] == "way/10" and museum["area"] > 1000
    assert [d["kind"] for d in c.dining] == ["cafe"]
    assert len(c.roads["major"]) == 1
    assert len(c.buildings) == 1


def test_mainland_shore_outweighs_many_islands():
    frame = box(0, 0, 1000, 1000)
    # Mainland shore heading east along y=500 (land north), crossing the whole frame.
    coast = [LineString([(-50, 500), (1050, 500)])]
    # Thirty small counter-clockwise islands in the sea to the south.
    for i in range(30):
        x, y = 20 + (i % 10) * 95, 50 + (i // 10) * 120
        coast.append(LineString([(x, y), (x + 30, y), (x + 30, y + 30), (x, y + 30), (x, y)]))
    sea = geo.sea_from_coastline(coast, frame)
    area = sum(p.area for p in sea)
    assert area == pytest.approx(1000 * 500 - 30 * 900, rel=1e-3)

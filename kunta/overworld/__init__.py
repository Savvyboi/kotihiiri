"""Illustrated overworld maps of municipalities (docs/overworld-architecture.md).

- `geo`: geometry helpers (shapely): EPSG:3067 projection, sea from coastline, generalization and
  compact SVG path encoding. Needs the `overworld` extra.
- `osm`: reads a municipality's OpenStreetMap extract (pyosmium) into map layers and landmark
  candidates. Needs the `overworld` extra.
- `model`: pure Python: landmark categories, ranking, tiers, dining clusters, camera framing and the
  per-municipality JSON the site draws (`site/src/data/overworld/{slug}.json`).
"""

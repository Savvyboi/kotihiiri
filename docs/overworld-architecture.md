# Overworld maps: architecture

Added 2026-12-16 at Savvas's request ("an overworld map for each municipality", from the
*Kotihiiri Overworld Map Implementation Plan*). Each municipality page gets an illustrated,
theme-park-style map of its centre: hero landmarks drawn 3–6× their real size on a 30° isometric
grid, a soft parchment base map, gentle stepped animations, and every landmark linked to the
municipality's decisions. This note is Gate 0 of the plan: what the audit found, what was chosen,
and where things plug in. The first six maps are the six large cities.

## What the audit found (Phase 0)

| Question | Answer |
|---|---|
| Framework | Astro 5 static site (`site/`), no UI framework; components are `.astro`, client code is plain TypeScript in `<script>` tags. |
| Build pipeline | Python package `kunta` and scripts under `scripts/`; data that needs the internet is fetched by GitHub Actions workflows that commit JSON back to the branch (`municipality-map.yml`, `facts.yml`, `city-images.yml`), because the build environment has no route out. |
| i18n | Finnish at `/`, Swedish at `/sv/`, English at `/en/`; strings in `site/src/i18n/{fi,sv,en}.ts`, pages under `site/src/pages/[...lang]/`. |
| CSS | Global stylesheets in `site/src/styles/`, light/dark/contrast through `postcss.config.mjs`, design rules in `site/DESIGN.md`. |
| Hosting | GitHub Pages today (≤ 1 GB, PLAN.md §2.3); a Cloudflare R2 copy at kotihiiri.eu is being prepared (M11). No tile server, no object storage with range requests served to readers yet. |
| Boundaries | `site/src/data/municipality-map.json` (Statistics Finland 1:4.5M and 1:1M, for the national map). Too coarse for a city map, so the overworld uses the OpenStreetMap boundary relation (admin_level 8). |
| Municipality pages | `site/src/pages/[...lang]/[city]/index.astro`; decisions come from `site/src/lib/data.ts` (`meetingFiles`, `bodies`). |

## Decision: illustrated SVG diorama (plan option B)

Savvas chose option B on 2026-12-16. Each map is drawn at build time into one self-contained SVG per
language (`/overworld/{slug}/{lang}.svg`), tilted by squashing the vertical axis to 0.8 (reads as a
~38° pitch), with landmark sprites standing upright on top. Why not MapLibre + PMTiles (option A):
a Finland PMTiles archive needs a host that serves HTTP range requests, which GitHub Pages cannot
take at that size, and a vector basemap would look like a map app rather than a diorama. The SVG
route has no WebGL and no extra library, works as a plain `<img>` without JavaScript, and its
illustrated look is drawn directly.

The target is ≤ 400 KB per SVG before gzip. The first six are over it (Finnish SVG, raw / gzip):
Helsinki 780 / 310 KB, Tampere 840 / 340 KB, Vantaa 1.0 MB / 410 KB, Turku 1.1 MB / 460 KB,
Oulu 1.3 MB / 550 KB, Espoo 1.5 MB / 600 KB. The map loads lazily, only near the viewport; most of
the weight is city blocks and forest outside the town centre, which is the next thing to coarsen.

## Data pipeline

```
config/overworld.yaml                 cities, municipality codes, detail boxes, source URLs
  │
  ├─ scripts/overworld/fetch_sources.py    (GitHub Actions only: .github/workflows/overworld.yml)
  │    Geofabrik finland-latest.osm.pbf ──osmium tags-filter──► admin boundaries ──► bbox per city
  │                                     ──osmium extract────► {slug}.osm.pbf ──pyosmium──► layers,
  │                                                            landmark candidates, dining venues, places
  │    LIPAS v2 (pools), Kirkanta v4 (libraries); Wikidata SPARQL is tried but robots.txt refuses it
  │    └─► data/overworld/src/{slug}.json            generalized geometry as SVG path data + candidates
  │
  └─ scripts/overworld/build.py           (anywhere, no network: kunta/overworld/model.py)
       categories, de-duplication, scores, tiers, DBSCAN dining zones, camera, tier-1 nudging, boats
       └─► site/src/data/overworld/{slug}.json        the map file the site draws
```

- **OpenStreetMap through Geofabrik.** Geofabrik's robots.txt disallows `.osm.pbf` for all bots and
  Overpass disallows `/api/`; Savvas approved one download a month of
  `/europe/finland-latest.osm.pbf` (`robots_exceptions` in `config/project.yaml`, 2026-12-16). The
  workflow caches the file by month. Never call Overpass from the site or the build.
- **LIPAS, Kirkanta, Wikidata** are enrichment: if one fails, the map is built from OSM alone and
  the failure is recorded in the source file's `lipas` / `kirkanta` / `wikidata` status.
  `query.wikidata.org` disallows bots in robots.txt, so Wikidata sitelinks are not fetched and fame
  comes from OSM tags instead (below). Wikidata is credited only when it was actually used.
- **Not yet used:** Museovirasto's RKY heritage areas (plan §5) and Statistics Finland's urban
  settlement (*taajama*) polygons. The camera is framed from the landmarks instead (below).
- Geometry is planar ETRS-TM35FIN (EPSG:3067) throughout, in whole metres; the map file also gives
  WGS84 `coords` and `coreBounds` as in the plan's data contract.
- Output is deterministic (PLAN.md §2.2 rule 10): `generatedAt` is the OSM extract's replication
  time, not the clock.

### Spatial rules (kunta/overworld/model.py)

- **Layers.** Sea is built from `natural=coastline` (land on the left; faces voted by probes either
  side, weighted by shore length). The per-city extract is padded 0.1° so no coastline way is cut
  inside the frame. Layers are generalized twice: finely inside the detail box, coarsely outside. Water, forest, parks, fields, beaches and the airport are unioned, simplified and stripped of
  slivers. Inside the city's `detail_bbox` buildings are merged into city blocks (buffer +5 m, union,
  −5 m), and streets, paths and tram lines are kept; outside it only main roads, rail and water.
- **Landmarks.** Categories: town hall, library, pool (indoor hall, outdoor pool, public sauna),
  church (stone, wooden, cathedral, Orthodox, modern), castle, museum (classic, art, industrial,
  open-air), culture, market, station, landmark (tower, lighthouse, ship, stadium, monument).
  Score = category base + fame + 2.5·ln(1 + footprint/100 m²), where fame is 10 for an OSM `wikidata`
  tag, 8 for `wikipedia`, 14 for `tourism=attraction`, 6 for heritage and a bonus for age (minus 30
  for a heritage-only place with no `wikidata`); a place with a bespoke sprite gets +45, and a bonus
  for a town hall named *kaupungintalo/valtuustotalo/stadshus* and a main library
  (*pääkirjasto/keskustakirjasto/Oodi/Metso*, or Kirkanta's main-library flag). Duplicates (a node
  inside its own building, OSM and LIPAS for the same pool) merge within 60–250 m.
- **Tiers.** Tier 1 (always shown, animated): one town hall, one main library, two pools, two castles,
  two churches, three museums, two other landmarks, a market, a station and a theatre, best first,
  plus the top three dining zones, 8–16 in all. Tier 2 (36) appears when zoomed in, tier 3 (60) when
  zoomed in further; landmarks outside the detail box are tier 3 at most.
- **Dining zones, never pins.** DBSCAN over bars, pubs, restaurants, cafés and nightclubs
  (eps 120 m, min 6); a cluster over ~1.3 km long is split again with a tighter radius. A cluster
  whose principal axis is 2.2× its width and whose venues mostly share one `addr:street` becomes an
  **avenue** (a lantern-lit ribbon named after the street); otherwise a **quarter** (inflated,
  Chaikin-smoothed hull, named after the nearest neighbourhood). Each keeps counts and five names.
- **Camera.** The tier-1 landmarks and zones, dropping those beyond 1.15× the 80th-percentile
  distance from the town hall, padded 18 %, at least 2.6 × 1.7 km, aspect 16:10, inside the detail
  box. `core_center` in the config can pin it. "Whole municipality" fits the municipality's frame.
- **Decluttering.** Tiers are filled greedily, skipping a landmark within 210 m of a better one
  already in the tier; places outside the municipal boundary are dropped.
- **Nudging.** Tier-1 icons closer than 210 m are pushed apart, at most 120 m, and the site draws a
  dotted leader line to the true spot. (The plan said 60 m; at city-centre density that left most
  hero icons overlapping.)

## Sprites and animation

- `site/src/lib/overworld/iso.ts`: the isometric kit. One projection, one ink (`#24303C`), one stroke
  weight, top-left light (lit left faces, shaded right faces), soft ground shadows; boxes, gable,
  hip and pyramid roofs, cylinders, cones, domes, onion domes, windows, columns, flags, steam, birds,
  trees, pools, lanterns, umbrellas, clocks.
- `site/src/lib/overworld/sprites.ts`: 29 archetypes and 10 bespoke landmarks (Helsinki Cathedral,
  Oodi, Turku Castle, Turku Cathedral, Näsinneula, the Tampere mills, Oulu's Toripolliisi and market
  hall, Heureka, Aalto's Otaniemi auditorium, the Tapiola central tower), plus a sailboat, a ferry
  and a cloud. Bespoke sprites are chosen by `site/src/data/overworld-landmarks.json` (city +
  name regex or Wikidata id), so a new landmark is one drawing and one line.
- Animatable parts are groups with `data-anim` (`flag`, `steam`, `window-glow`, `water-ripple`,
  `lanterns`, `bird`, `pennant`, `banner`, `clock`, `book`, `diving-board`).
  `site/src/lib/overworld/overworld.css` drives them with `steps()` keyframes, out of phase per
  landmark. Sprites are `<symbol>`s placed with `<use>`, so per-landmark state reaches the art
  through inherited custom properties: `--d` (phase), `--glow` (window light on a poke), `--glow-anim`.
- Animations stop under `prefers-reduced-motion`, with the pause button, when the map is off screen
  and when the tab is hidden. Boats move along ferry routes at ~8 frames a second.
- Palettes: summer (the plan's Nordic print palette), winter (`ow-winter`: snow, ice and falling
  snow), and an evening palette with lit windows that follows the site's dark theme.

## Page integration

- `site/src/components/OverworldMap.astro`, on every municipality page that has a map file, under
  the recent-decisions digest.
- Without JavaScript the SVG is an `<img>` (lazy) with its own idle animations, and every place is
  in the list below it. With JavaScript (`site/src/lib/overworld/client.ts`) the SVG is fetched when
  the section is within 400 px of the viewport and inlined: drag, Ctrl/⌘ + wheel, pinch, buttons and
  arrow keys to move; tiers appear by zoom; sprites grow at about a third of the map's rate; filter
  chips (Civic, Libraries, Pools, Heritage and museums, Dining and bars); Town centre / Whole
  municipality; winter map; pause.
- **Civic links** (`site/src/lib/overworld/civic.ts`, at build time): the town hall lists the latest
  council and board meetings; other places list agenda items from about the last 18 months whose
  title names them (distinctive words of the name, e.g. "Oodi", "Yrjönkadun"), else items on their
  topic (*kirjasto*, *uimahalli*), each linking to the item, plus a site search for the name.
- **Accessibility.** The inline map is `aria-hidden`; the list ("Places as a list") is the
  accessible version, with a "Show on the map" button per place that pans there and opens its
  popover. The popover is the same entry, moves focus to its close button and closes with Escape.
- Attribution under the map: © OpenStreetMap contributors (ODbL), and LIPAS, Kirjastot.fi and
  Wikidata where used.

## Not done yet (next steps of the plan)

- The other 90 municipalities: add them to `config/overworld.yaml` with a detail box (a QA report
  per plan Phase 4 should flag a missing town hall, main library or dining zone).
- Bring every SVG under 400 KB (coarser blocks and forest outside the detail box).
- Museovirasto RKY heritage quarters, *taajama* framing, a flat (2D) toggle, a static raster preview,
  and Playwright tests in CI (the checks were run by hand for the first PR).
- The plan's Tier-2 sprite atlas (`spreet`) and MapLibre style files belong to option A and are not
  needed for option B.

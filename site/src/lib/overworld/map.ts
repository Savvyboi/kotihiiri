// Overworld map: from site/src/data/overworld/{slug}.json to one self-contained SVG per language.
//
// The base map is drawn in metres (EPSG:3067 from the file's origin, y down) and tilted by squashing
// y (TILT), which reads as a ~38° pitched diorama. Landmark sprites stand upright on top at their
// (nudged) positions, sorted back to front. The SVG carries its own stylesheet (overworld.css), so
// it works as a plain <img> without JavaScript; OverworldMap.astro inlines it for pan, zoom, filters
// and popovers. Docs: docs/overworld-architecture.md.

import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { sprite, AMBIENT, TREE_STAMPS } from './sprites';
import css from './overworld.css?raw';
import overrides from '../../data/overworld-landmarks.json';

export const TILT = 0.8;
const DATA_DIR = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../../data/overworld');

type L3 = { fi: string; sv: string; en: string };
export interface OwCivicQuery { bodyKinds: string[]; keywords: string[]; topic?: string[] }
export interface OwPoi {
  id: string; category: string; group: string; sprite: string; fallbackSprite: string; animationPreset: string;
  tier: number; xy: [number, number]; displayXY: [number, number]; coords: [number, number]; name: L3;
  wikidata: string | null; website: string | null; sources: string[]; keywords: string[]; civicQuery: OwCivicQuery;
}
export interface OwZone {
  id: string; kind: 'dining_avenue' | 'dining_quarter'; tier: number; geometryType: string; xy: [number, number][];
  labelXY: [number, number]; name: L3; street: string; stats: { restaurants: number; bars: number; cafes: number };
  count: number; highlights: string[]; animationPreset: string; civicQuery: OwCivicQuery;
}
export interface OwMap {
  schemaVersion: number; municipalityCode: string; slug: string; landscape?: string; generatedAt: string;
  origin: [number, number];
  camera: { core: number[]; detail: number[]; frame: number[]; coreBounds: number[][]; defaultPitch: number };
  boundary: string; layers: Record<string, string>;
  labels: { kind: string; xy: [number, number]; name: L3 }[];
  ambient: { id: string; kind: string; path: [number, number][] }[];
  pois: OwPoi[]; zones: OwZone[]; attribution: string[];
}

interface Override { city: string; name?: string; wikidata?: string; sprite: string; preset?: string }

const cache = new Map<string, OwMap | null>();
/** The map file of a municipality, with bespoke-landmark overrides applied; null if none. */
export function overworld(slug: string): OwMap | null {
  if (!cache.has(slug)) {
    const p = path.join(DATA_DIR, `${slug}.json`);
    if (!fs.existsSync(p)) { cache.set(slug, null); return null; }
    const data = JSON.parse(fs.readFileSync(p, 'utf8')) as OwMap;
    for (const poi of data.pois) {
      const o = (overrides as Override[]).find((r) => r.city === slug && (
        (r.wikidata && r.wikidata === poi.wikidata) || (r.name && new RegExp(r.name, 'i').test(poi.name.fi))));
      if (o) { poi.sprite = o.sprite; if (o.preset) poi.animationPreset = o.preset; }
    }
    cache.set(slug, data);
  }
  return cache.get(slug) ?? null;
}

export function overworldSlugs(): string[] {
  if (!fs.existsSync(DATA_DIR)) return [];
  return fs.readdirSync(DATA_DIR).filter((f) => f.endsWith('.json')).map((f) => f.replace(/\.json$/, '')).sort();
}

const esc = (s: string) => s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
const r1 = (n: number) => Math.round(n * 10) / 10;

/** Map position (tilted) of an EPSG:3067 point. */
export function project(m: OwMap, xy: [number, number]): [number, number] {
  return [r1(xy[0] - m.origin[0]), r1((m.origin[1] - xy[1]) * TILT)];
}

/** A box [minx, miny, maxx, maxy] in EPSG:3067 as a tilted viewBox "x y w h". */
export function viewBox(m: OwMap, b: number[]): string {
  const [x0, y0] = project(m, [b[0], b[3]]);
  const [x1, y1] = project(m, [b[2], b[1]]);
  return `${x0} ${y0} ${r1(x1 - x0)} ${r1(y1 - y0)}`;
}

/** Sprite size: one sprite unit in map metres at the default view (about 1 px on an 1100 px map). */
export function spriteScale(m: OwMap): number {
  const [x0, , x1] = m.camera.core;
  return r1(((x1 - x0) / 1100) * 1.0 * 100) / 100;
}

function layer(m: OwMap, name: string, cls: string, extra = ''): string {
  const d = m.layers[name];
  return d ? `<path class="${cls}" d="${d}"${extra}/>` : '';
}

const GROUP_ORDER = ['civic', 'library', 'pool', 'heritage', 'dining'];

export function renderMap(m: OwMap, locale: 'fi' | 'sv' | 'en', title: string): string {
  const k = spriteScale(m);
  const [fx0, fy0, fx1, fy1] = m.camera.frame;
  const frame = viewBox(m, [fx0, fy0, fx1, fy1]);
  const core = viewBox(m, m.camera.core);
  const detail = viewBox(m, m.camera.detail);
  const [vx, vy, vw, vh] = frame.split(' ').map(Number);
  const tilt = `transform="scale(1 ${TILT})"`;
  const name = (n: L3) => esc(n[locale] || n.fi);

  // Base layers, back to front. Shapes drawn more than once (water with its contour lines, blocks
  // with their shadow side, forest with its tree pattern) are defined once and reused.
  const shapes = ['sea', 'water', 'blocks', 'forest', 'rivers', 'street', 'minor', 'major', 'rail'].filter((n) => m.layers[n]);
  const shapeDefs = shapes.map((n) => `<path id="ow-l-${n}" d="${m.layers[n]}"/>`).join('');
  const use = (n: string, cls: string, extra = '') => (m.layers[n] ? `<use href="#ow-l-${n}" class="${cls}"${extra}/>` : '');
  const base = [
    `<rect class="ow-land" x="${vx - 2000}" y="${vy / TILT - 2000}" width="${vw + 4000}" height="${vh / TILT + 4000}"/>`,
    layer(m, 'farmland', 'ow-farm'),
    use('forest', 'ow-forest'),
    use('forest', 'ow-forest-trees'),
    layer(m, 'park', 'ow-park'),
    layer(m, 'beach', 'ow-beach'),
    layer(m, 'airport', 'ow-airport'),
    layer(m, 'plaza', 'ow-plaza'),
    // water with two soft contour lines along the shore
    use('sea', 'ow-shore2'), use('water', 'ow-shore2'),
    use('sea', 'ow-shore1'), use('water', 'ow-shore1'),
    use('rivers', 'ow-river'), layer(m, 'streams', 'ow-stream'),
    use('sea', 'ow-water'), use('water', 'ow-water'),
    use('rivers', 'ow-river-in'),
    use('blocks', 'ow-block-side', ' transform="translate(0 7)"'),
    use('blocks', 'ow-block'),
    layer(m, 'path', 'ow-path'),
    use('street', 'ow-street-case'), use('minor', 'ow-minor-case'), use('major', 'ow-major-case'),
    use('street', 'ow-street'), use('minor', 'ow-minor'), use('major', 'ow-major'),
    use('rail', 'ow-rail-case'), use('rail', 'ow-rail'), layer(m, 'tram', 'ow-tram'),
    layer(m, 'ferry', 'ow-ferry'),
  ].join('');

  // Outside the municipality: a paper wash, and a stitched boundary line.
  const outer = `M${vx - 4000} ${vy / TILT - 4000}h${vw + 8000}v${vh / TILT + 8000}h${-(vw + 8000)}Z`;
  const mask = m.boundary
    ? `<path class="ow-outside" fill-rule="evenodd" d="${outer}${m.boundary}"/><path class="ow-boundary" d="${m.boundary}"/>`
    : '';

  // Dining zones (under the sprites): quarters as dotted areas, avenues as lantern-lit ribbons.
  const zones = m.zones.map((z) => {
    const pts = z.xy.map((p) => project(m, p).join(' '));
    const shape = z.geometryType === 'avenue'
      ? `<path class="ow-avenue" d="M${pts.join('L')}"/><path class="ow-avenue-lights" d="M${pts.join('L')}"/>`
      : `<path class="ow-quarter" d="M${pts.join('L')}Z"/>`;
    return `<g class="ow-zone" data-group="dining" data-tier="${z.tier}">${shape}</g>`;
  }).join('');

  // Places: district names.
  const labels = m.labels.map((l) => {
    const [x, y] = project(m, l.xy);
    return `<text class="ow-label ow-label-${l.kind}" x="${x}" y="${y}">${name(l.name)}</text>`;
  }).join('');

  // Sprites: landmarks and tier-1 dining vignettes, back to front.
  type Item = { id: string; group: string; tier: number; spriteName: string; preset: string; xy: [number, number]; disp: [number, number]; label: string };
  const items: Item[] = [
    ...m.pois.map((p) => ({ id: p.id, group: p.group, tier: p.tier, spriteName: p.sprite, preset: p.animationPreset, xy: p.xy, disp: p.displayXY, label: name(p.name) })),
    ...m.zones.filter((z) => z.tier === 1).map((z) => ({ id: z.id, group: 'dining', tier: 1, spriteName: 'dining_quarter', preset: z.animationPreset, xy: z.labelXY, disp: z.labelXY, label: name(z.name) })),
  ];
  items.sort((a, b) => a.disp[1] === b.disp[1] ? a.id.localeCompare(b.id) : b.disp[1] - a.disp[1]);
  const used = new Set<string>();
  const sprites = items.map((it, i) => {
    const [x, y] = project(m, it.disp);
    const [tx, ty] = project(m, it.xy);
    used.add(it.spriteName);
    const s = it.tier === 1 ? k : it.tier === 2 ? k * 0.62 : k * 0.45;
    const leader = (Math.abs(tx - x) + Math.abs(ty - y) > 4)
      ? `<path class="ow-leader" d="M${tx} ${ty}L${x} ${y}"/><circle class="ow-pin" cx="${tx}" cy="${ty}" r="${r1(k * 2)}"/>`
      : '';
    const phase = `--d:-${r1((i * 1.37) % 9)}s${it.preset === 'lamp_glow' ? ';--glow-anim:ow-lamp' : ''}`;
    const tag = it.tier === 1 ? `<g class="ow-tag"><text y="15">${it.label}</text></g>` : '';
    return `${leader}<g class="ow-poi ow-${it.group} preset-${it.preset}" data-id="${esc(it.id)}" data-group="${it.group}" data-tier="${it.tier}" data-x="${x}" data-y="${y}" data-s="${r1(s * 1000) / 1000}" transform="translate(${x} ${y}) scale(${r1(s * 1000) / 1000})" style="${phase}"><use href="#s-${it.spriteName}"/>${tag}</g>`;
  }).join('');
  const defs = [...used].sort().map((n) => `<symbol id="s-${n}" overflow="visible"><g class="ow-art">${sprite(n)}</g></symbol>`).join('');

  // Ambient life: boats on ferry routes or open water.
  const boats = m.ambient.map((a, i) => {
    const [x, y] = project(m, a.path[0]);
    const fn = AMBIENT[a.kind === 'ferry' ? 'ferry' : 'sailboat'];
    const pathAttr = a.path.length > 1 ? ` data-path="${a.path.map((p) => project(m, p).join(',')).join(' ')}"` : '';
    return `<g class="ow-ambient" data-id="${a.id}"${pathAttr} transform="translate(${x} ${y}) scale(${r1(k * 1000) / 1000})"><g class="ow-bob" style="animation-delay:-${i * 1.7}s">${fn()}</g></g>`;
  }).join('');
  const [cx0, cy0, cw] = core.split(' ').map(Number);
  const cloud = `<g class="ow-cloud-drift"><g transform="translate(${r1(cx0 + cw * 0.2)} ${r1(cy0 + 120)}) scale(${r1(k * 6 * 100) / 100})">${AMBIENT.cloud()}</g></g>`;

  const fs0 = r1((cw / 1100) * 12);
  const patterns = `<pattern id="ow-trees" patternUnits="userSpaceOnUse" width="90" height="70"><g class="ow-tree-stamp" transform="translate(20 40) scale(2.2 ${r1(2.2 / TILT * 100) / 100})">${TREE_STAMPS.spruce}</g><g class="ow-tree-stamp" transform="translate(65 15) scale(2 ${r1(2 / TILT * 100) / 100})">${TREE_STAMPS.birch}</g></pattern>` +
    `<pattern id="ow-dots" patternUnits="userSpaceOnUse" width="24" height="24"><circle cx="6" cy="6" r="3.2" class="ow-dot"/><circle cx="18" cy="18" r="3.2" class="ow-dot"/></pattern>`;

  return `<svg xmlns="http://www.w3.org/2000/svg" class="ow-svg" viewBox="${core}" data-frame="${frame}" data-core="${core}" data-detail="${detail}" data-k="${k}" preserveAspectRatio="xMidYMid slice" role="img" aria-label="${esc(title)}" style="--ow-fs:${fs0}">` +
    `<title>${esc(title)}</title><style><![CDATA[${css}]]></style><defs>${patterns}${shapeDefs}${defs}</defs>` +
    `<g class="ow-base" ${tilt}>${base}${mask}</g>` +
    `<g class="ow-zones">${zones}</g><g class="ow-ambient-layer">${boats}</g>` +
    `<g class="ow-labels">${labels}</g><g class="ow-sprites">${sprites}</g>${cloud}</svg>`;
}

export { GROUP_ORDER };

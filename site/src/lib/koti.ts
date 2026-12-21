// The "koti" theme (sv "hem"): colours and drawn motifs that change with the municipality being read
// (site/KOTI.md has the research behind each choice). The six cities have palettes and skylines of
// their own; every other municipality gets one from two facts about it: the colour of its coat of
// arms (KOTI_PLACES, from scripts/koti-tinctures.mjs, checked by eye) and its landscape (sea and
// archipelago, lakes, river, Ostrobothnian plain, ridge and forest, or fells). National pages use
// "suomi", lakes and forest.
//
// Each municipality's colours are served as a small stylesheet, /koti/<id>.css
// (src/pages/koti/[id].css.ts), loaded only when the reader picks the theme; the shapes that use
// them are in src/styles/koti.css. Every pair of colours that carries text or a needed boundary is
// checked against WCAG 2.2 AA by scripts/check-koti-contrast.mjs (`npm run check:koti`).
// Pure TypeScript with no Astro imports, so that check can run it directly in Node.

export type Landscape = 'saaristo' | 'jarvi' | 'joki' | 'lakeus' | 'harju' | 'tunturi';
export type Tincture = 'punainen' | 'sininen' | 'vihrea' | 'musta';

export interface Colours {
  primary: string; onPrimary: string; accent: string;
  bg: string; surface: string; surface2: string; tint: string;
  text: string; muted: string; border: string; rule: string; link: string;
  jaa: string; ei: string;
}
export interface Koti {
  id: string;
  /** The idea in a few words, Finnish (shown nowhere yet; documentation and tests). */
  idea: string;
  light: Colours; dark: Colours;
  /** Low contrast ("pehmeä"): the light palette on a greyer paper with softer ink and a calmer
   *  field. Derived from `light` by softColours(); still AA for every checked pair. */
  soft: Colours;
  /** Hero band drawing (600 × 60 tile) and the rule under section titles (tile × 8). */
  skyline: Skyline; rule: Rule;
  radius: string;
}

// ---------------------------------------------------------------- colour arithmetic (WCAG 2.2)
const rgb = (hex: string): [number, number, number] => {
  let h = hex.replace('#', '');
  if (h.length === 3) h = [...h].map((c) => c + c).join('');
  return [0, 2, 4].map((i) => parseInt(h.slice(i, i + 2), 16)) as [number, number, number];
};
const lin = (c: number) => { const s = c / 255; return s <= 0.04045 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4; };
export const luminance = (hex: string) => { const [r, g, b] = rgb(hex).map(lin); return 0.2126 * r + 0.7152 * g + 0.0722 * b; };
export const contrast = (a: string, b: string) => {
  const [x, y] = [luminance(a), luminance(b)].sort((p, q) => q - p);
  return (x + 0.05) / (y + 0.05);
};
/** a mixed with b, t of b (0…1), as #rrggbb. */
export const mix = (a: string, b: string, t: number) =>
  '#' + rgb(a).map((v, i) => Math.round(v * (1 - t) + rgb(b)[i] * t).toString(16).padStart(2, '0')).join('');

// ---------------------------------------------------------------- drawings
import { R, dome, tri, spruce, forest, wave, ground, house, hill, type Skyline, type Rule } from './koti-draw.ts';
import { LANDMARKS } from './koti-landmarks.ts';
export type { Skyline, Rule };

const SKYLINES: Record<string, Skyline> = {
  // Helsinki: the cathedral's dome and four small domes over Senate Square, the railway station's
  // granite clock tower, Jugend blocks, the sea and a ferry. Copper green and waves in the accent.
  helsinki: {
    ground: { deep: ground(52), light: wave(54, 2.5, 20, 600, 1.6) },
    deep: [
      ground(52),
      // cathedral
      R(78, 34, 64, 18), R(98, 22, 24, 12), dome(110, 22, 12), R(109, 6, 2, 5), R(84, 30, 8, 4), dome(88, 30, 4), R(128, 30, 8, 4), dome(132, 30, 4),
      ...[82, 92, 102, 112, 122, 132].map((x) => R(x, 40, 3, 12)),
      // Jugend blocks with towers
      R(160, 36, 46, 16), tri(160, 36, 20, 8), R(190, 28, 10, 8), tri(188, 28, 14, 9), R(214, 40, 34, 12),
      // railway station and clock tower
      R(262, 38, 86, 14), dome(305, 38, 22), R(352, 10, 12, 42), R(350, 8, 16, 4), tri(352, 8, 12, 6),
      // harbour blocks
      R(380, 42, 40, 10), R(424, 38, 24, 14),
      // ferry
      'M468 50l8 -8h74l10 8z', R(486, 36, 48, 6), R(510, 30, 6, 6),
      // granite rocks
      hill(560, 52, 40, 6),
    ].join(''),
    light: [dome(110, 22, 9), dome(88, 30, 2.6), dome(132, 30, 2.6), wave(54, 2.5, 20, 600, 1.6), R(355, 16, 6, 6)].join(''),
  },
  // Espoo: Nuuksio's spruce forest on granite, the shore of the Gulf of Finland, and Otaniemi:
  // the fan of Aalto's main building and Dipoli's rock-and-copper roof. Brick red in the accent.
  espoo: {
    ground: { deep: ground(52), light: wave(55, 2, 24, 600, 1.6) },
    deep: [
      ground(52),
      ...[10, 26, 40, 58, 72, 88, 104].map((x, i) => spruce(x, 52, 34 + (i % 3) * 8)),
      hill(110, 52, 60, 10),
      // Aalto's auditorium fan
      'M190 52v-14l46 -14v28z', R(236, 34, 60, 18),
      // Dipoli
      'M310 52l6 -12l14 -6l12 4l12 -8l14 6l10 16z',
      // Tapiola central tower
      R(398, 14, 14, 38), R(396, 10, 18, 4),
      ...[440, 456, 470, 486, 504, 520, 536, 552, 568, 584].map((x, i) => spruce(x, 52, 26 + (i % 4) * 7)),
    ].join(''),
    light: [...[196, 204, 212, 220, 228].map((x, i) => R(x, 40 - i * 2.4, 3, 12 + i * 2.4)), R(240, 40, 52, 3), wave(55, 2, 24, 600, 1.6)].join(''),
  },
  // Tampere: the red-brick mills along the Tammerkoski rapids (Finlayson, Tampella) with their
  // saw-tooth roofs and chimneys, the Näsinneula tower on the Pyynikki-Näsijärvi ridge, and the
  // rapids. Lake blue in the accent.
  tampere: {
    ground: { deep: ground(50), light: wave(53, 3, 15, 600, 2) },
    deep: [
      ground(50),
      // ridge with Näsinneula
      hill(0, 50, 150, 10), R(62, 6, 4, 38), 'M56 12h16l-3 6h-10z', R(63, 0, 2, 6),
      // mills with saw-tooth roofs
      R(160, 32, 120, 18), ...[160, 180, 200, 220, 240, 260].map((x) => `M${x} 32l20 -8v8z`),
      R(286, 22, 70, 28), R(296, 18, 50, 4),
      // chimneys
      R(288, 0, 7, 22), R(178, 6, 6, 18), R(366, 8, 6, 42),
      R(380, 30, 90, 20), ...[380, 400, 420, 440].map((x) => `M${x} 30l20 -8v8z`),
      // Tammerkoski bridge
      'M480 50v-8h120v8h-10a20 10 0 0 0 -40 0h-20a20 10 0 0 0 -40 0z',
    ].join(''),
    light: [
      ...[166, 186, 206, 226, 246, 266, 386, 406, 426, 446].map((x) => R(x, 38, 6, 6)),
      ...[292, 304, 316, 328, 340].map((x) => R(x, 30, 6, 8)),
      wave(53, 3, 15, 600, 2),
    ].join(''),
  },
  // Vantaa: the Vantaanjoki winding through fields and the Sipoonkorpi forest edge, Tikkurila's
  // Heureka sphere, and the airport: a control tower, runway lights and a plane climbing.
  vantaa: {
    ground: { deep: ground(52), light: '' },
    deep: [
      ground(52),
      ...[8, 22, 36, 50, 64].map((x, i) => spruce(x, 52, 24 + (i % 2) * 10)),
      // Heureka
      dome(120, 52, 16), R(140, 40, 40, 12),
      // fields with a barn
      house(212, 52, 26, 10),
      // control tower and terminal
      R(330, 12, 6, 40), R(322, 6, 22, 8), R(350, 40, 110, 12),
      // plane
      'M470 26l50 -10l10 -5l6 1l-4 7l-50 12l-6 8h-5l2 -9l-8 2l-4 4h-4l2 -6z',
    ].join(''),
    light: [
      // runway lights
      ...[480, 496, 512, 528, 544, 560, 576, 592].map((x) => R(x, 49, 5, 2)),
      // river
      'M60 56c40 -6 80 6 120 0s80 -6 120 0s80 6 120 0v2c-40 6 -80 -6 -120 0s-80 6 -120 0s-80 -6 -120 0z',
      R(326, 8, 14, 3),
    ].join(''),
  },
  // Oulu: the Oulujoki delta at the Bothnian Bay, the tarred wooden houses of Pikisaari, the
  // cathedral's spire, Aalto's silo at Toppilansalmi, and the northern lights above (accent).
  oulu: {
    ground: { deep: ground(52), light: wave(55, 2, 30, 600, 1.4) },
    deep: [
      ground(52),
      // Pikisaari houses
      house(10, 52, 22, 10), house(36, 52, 18, 8), house(58, 52, 24, 11), house(86, 52, 20, 9),
      // cathedral
      R(150, 32, 40, 20), R(162, 16, 16, 16), tri(162, 16, 16, 14), R(169, 0, 2, 4),
      // town
      R(200, 36, 30, 16), R(234, 30, 22, 22), R(260, 38, 40, 14),
      // Aalto silo
      R(330, 18, 34, 34), 'M330 18l17 -8l17 8z',
      // delta islands
      hill(400, 52, 60, 4), hill(470, 52, 50, 5), hill(540, 52, 60, 3),
    ].join(''),
    light: [
      'M380 22c40 -16 80 4 120 -6s60 -14 100 -4v4c-40 -10 -60 -6 -100 4s-80 -10 -120 6z',
      'M400 32c40 -12 70 6 110 -4s60 -10 90 -2v3c-30 -8 -50 -6 -90 2s-70 -8 -110 4z',
      wave(55, 2, 30, 600, 1.4),
    ].join(''),
  },
  // Turku: the cathedral's tower over the River Aura, the medieval castle at the river mouth,
  // a bridge, and the Föri ferry. Arms' gold in the accent.
  turku: {
    ground: { deep: ground(52), light: wave(55, 2, 20, 600, 1.6) },
    deep: [
      ground(52),
      // cathedral
      R(40, 34, 70, 18), 'M40 34l35 -10l35 10z', R(98, 10, 18, 42), tri(98, 10, 18, 10), R(106, -2, 2, 6),
      // riverside buildings
      R(130, 40, 40, 12), R(176, 36, 26, 16),
      // bridge
      'M210 52v-10h110v10h-8a47 8 0 0 0 -94 0z',
      // castle
      R(400, 26, 120, 26), R(412, 14, 26, 12), R(470, 18, 30, 8), ...[400, 412, 424, 436, 448, 460, 472, 484, 496, 508].map((x) => R(x, 22, 6, 4)),
      // Föri
      'M548 50l4 -6h40l4 6z', R(560, 38, 22, 6),
    ].join(''),
    light: [R(104, 20, 6, 8), R(418, 30, 6, 8), R(478, 30, 6, 8), R(498, 30, 6, 8), wave(55, 2, 20, 600, 1.6)].join(''),
  },
  // Landscapes, for every other municipality. Each repeats across the header.
  // Sea and archipelago: wooded skerries, a lighthouse, a sail, waves.
  saaristo: {
    deep: [ground(50), hill(0, 50, 150, 10), forest(14, 130, 46, 14, 26, 9, 1), hill(210, 50, 70, 5), forest(222, 266, 48, 10, 16, 8, 2),
      hill(340, 50, 170, 12), forest(352, 494, 44, 14, 28, 9, 3), R(540, 20, 8, 30), 'M538 20l6 -8l6 8z', 'M300 46l4 -3h26l3 3z', R(314, 22, 2, 21), 'M316 24l14 18h-14z'].join(''),
    light: [R(541, 16, 6, 3), wave(53, 2.5, 20, 600, 1.8), wave(57.5, 1.5, 30, 600, 1.2)].join(''),
  },
  // Lakes: the far shore's spruce forest, a red cottage and sauna by a jetty, still water.
  jarvi: {
    deep: [ground(46), forest(0, 230, 46, 12, 30, 8, 4), house(250, 46, 22, 9), house(280, 46, 12, 6), R(292, 44, 40, 2), forest(360, 600, 46, 12, 32, 8, 5)].join(''),
    light: [R(0, 49, 600, 1.8), R(30, 53, 190, 1.4), R(360, 53, 200, 1.4), R(250, 57, 120, 1.2), R(255, 40, 5, 4)].join(''),
  },
  // River valley: wooded banks, a mill, a stone arch bridge, the river winding below.
  joki: {
    deep: [ground(50), forest(0, 140, 50, 12, 28, 8, 6), house(150, 50, 24, 10), R(180, 30, 6, 20), 'M210 50v-8h140v8h-10a60 8 0 0 0 -120 0z',
      forest(360, 520, 50, 12, 26, 8, 7), house(530, 50, 22, 9), house(556, 50, 16, 7)].join(''),
    light: ['M0 54c50 -6 100 6 150 0s100 -6 150 0s100 6 150 0s100 -6 150 0v2.4c-50 -6 -100 6 -150 0s-100 -6 -150 0s-100 6 -150 0s-100 6 -150 0z', R(156, 43, 5, 4), R(536, 43, 5, 4)].join(''),
  },
  // Ostrobothnian plain: open fields to the horizon dotted with hay barns, a church, a far treeline.
  lakeus: {
    deep: [ground(48), forest(0, 600, 48, 4, 9, 6, 8), ...[20, 70, 132, 176, 236, 300, 344, 420, 470, 530, 572].map((x, i) => house(x, 48 + (i % 3), 14 + (i % 4) * 3, 5 + (i % 3) * 2)),
      R(392, 20, 10, 28), tri(392, 20, 10, 14), R(380, 34, 34, 14)].join(''),
    light: [R(0, 51.5, 600, 1.4), R(0, 55, 600, 1.4), R(0, 58.5, 600, 1.4), R(395, 26, 4, 5)].join(''),
  },
  // Ridge and forest: an esker (harju) carrying a dense spruce forest, lakes on either side.
  harju: {
    deep: ['M0 54c80 -16 180 -18 300 -10s200 10 300 -2v18H0z', forest(0, 600, 50, 14, 30, 7, 9)].join(''),
    light: [wave(56, 1.5, 40, 600, 1.4)].join(''),
  },
  // Fells: rounded fells, snow on the tops, forest at their feet, the northern lights.
  tunturi: {
    deep: [ground(52), hill(-20, 52, 200, 26), hill(140, 52, 240, 34), hill(360, 52, 180, 22), hill(500, 52, 140, 16), forest(0, 600, 52, 8, 16, 7, 10)].join(''),
    light: ['M232 22c20 -6 36 -6 56 0l-6 3c-14 -4 -30 -4 -44 0z', 'M410 30c12 -4 24 -4 36 0l-5 2c-8 -2 -18 -2 -26 0z', 'M20 12c60 -10 120 6 180 -4v3c-60 10 -120 -6 -180 4z'].join(''),
  },
};
SKYLINES.suomi = SKYLINES.jarvi;

const RULES: Record<string, Rule> = {
  aallot: { w: 16, d: 'M0 4q4 -4 8 0t8 0v3q-4 -4 -8 0t-8 0z', fill: true }, // waves
  tiili: { w: 16, d: 'M0 0h7v3h-7zM8 0h8v3h-8zM0 4h3v3h-3zM4 4h8v3h-8zM13 4h3v3h-3z', fill: true }, // brick bond
  kuusi: { w: 10, d: 'M0 8l5 -8l5 8z', fill: true }, // spruce tops
  kiitorata: { w: 18, d: 'M0 6h18v2h-18zM0 1h11v3h-11z', fill: true }, // runway centre line
  revontuli: { w: 32, d: 'M0 5c8 -6 16 4 32 -2v3c-16 6 -24 -4 -32 2z', fill: true }, // aurora ribbon
  linna: { w: 12, d: 'M0 4h12v4h-12zM0 0h6v4h-6z', fill: true }, // castle battlements
  vako: { w: 8, d: 'M0 0h8v2h-8zM0 3h8v2h-8zM0 6h8v2h-8z', fill: true }, // ploughed furrows
  ranta: { w: 8, d: 'M0 0h8v4h-8zM0 6h8v2h-8z', fill: true }, // shore and its reflection
  meanderi: { w: 24, d: 'M0 5c6 -6 12 -6 12 0s6 6 12 0v3c-6 6 -12 6 -12 0s-6 -6 -12 0z', fill: true }, // river bends
  vaarat: { w: 24, d: 'M0 8c3 -10 9 -10 12 0c3 -6 9 -6 12 0z', fill: true }, // fells
};

// ---------------------------------------------------------------- the six cities and Suomi
const VOTE_LIGHT = { jaa: '#24784a', ei: '#b5202d' };
const VOTE_DARK = { jaa: '#5fd39a', ei: '#ff8a7e' };

const CITIES: Omit<Koti, 'soft'>[] = [
  {
    id: 'helsinki', idea: 'Graniitti, kupari ja meri', skyline: SKYLINES.helsinki, rule: RULES.aallot, radius: '2px',
    light: { primary: '#134a70', onPrimary: '#ffffff', accent: '#8fd1bd', bg: '#fbfaf7', surface: '#ffffff', surface2: '#eeece6', tint: '#e5eef4', text: '#16202a', muted: '#535e69', border: '#d9d5cc', rule: '#16202a', link: '#0f4f86', ...VOTE_LIGHT },
    dark: { primary: '#134a70', onPrimary: '#ffffff', accent: '#8fd1bd', bg: '#0e141b', surface: '#141c25', surface2: '#1b2530', tint: '#172636', text: '#eef2f5', muted: '#a9b5c0', border: '#2c3a48', rule: '#eef2f5', link: '#9cc8f0', ...VOTE_DARK },
  },
  {
    id: 'espoo', idea: 'Metsä, kallio ja Aallon tiili', skyline: SKYLINES.espoo, rule: RULES.kuusi, radius: '10px',
    light: { primary: '#1f4a37', onPrimary: '#ffffff', accent: '#e08a5f', bg: '#fafaf6', surface: '#ffffff', surface2: '#ebefe6', tint: '#e4eee6', text: '#15201a', muted: '#4d5b52', border: '#d3dbd1', rule: '#15201a', link: '#1d6644', ...VOTE_LIGHT },
    dark: { primary: '#1f4a37', onPrimary: '#ffffff', accent: '#e08a5f', bg: '#0f1612', surface: '#151e19', surface2: '#1b2620', tint: '#18281f', text: '#edf3ee', muted: '#a8b8ad', border: '#2b3a31', rule: '#edf3ee', link: '#8fd4ac', ...VOTE_DARK },
  },
  {
    id: 'tampere', idea: 'Punatiili, savupiiput ja koski', skyline: SKYLINES.tampere, rule: RULES.tiili, radius: '0',
    light: { primary: '#8f2e1c', onPrimary: '#ffffff', accent: '#8cc3e6', bg: '#fbf8f5', surface: '#ffffff', surface2: '#f1e7e0', tint: '#f6e8e2', text: '#211512', muted: '#644f49', border: '#e3d4cc', rule: '#211512', link: '#8f2e1c', ...VOTE_LIGHT },
    dark: { primary: '#8f2e1c', onPrimary: '#ffffff', accent: '#8cc3e6', bg: '#161010', surface: '#1e1614', surface2: '#261c19', tint: '#2e1a15', text: '#f6ece8', muted: '#c4aea6', border: '#3d2c27', rule: '#f6ece8', link: '#f2a58f', ...VOTE_DARK },
  },
  {
    id: 'vantaa', idea: 'Joki, pellot ja kiitorata', skyline: SKYLINES.vantaa, rule: RULES.kiitorata, radius: '6px',
    light: { primary: '#0e5a5e', onPrimary: '#ffffff', accent: '#f0b43c', bg: '#f9faf8', surface: '#ffffff', surface2: '#e8efe9', tint: '#e2f0ef', text: '#122022', muted: '#4b5d5e', border: '#d3dfdd', rule: '#122022', link: '#0b6469', ...VOTE_LIGHT },
    dark: { primary: '#0e5a5e', onPrimary: '#ffffff', accent: '#f0b43c', bg: '#0d1516', surface: '#131d1e', surface2: '#192627', tint: '#142a2b', text: '#ecf4f3', muted: '#a3b9b8', border: '#2a3b3c', rule: '#ecf4f3', link: '#86d6d3', ...VOTE_DARK },
  },
  {
    id: 'oulu', idea: 'Suisto, terva ja revontulet', skyline: SKYLINES.oulu, rule: RULES.revontuli, radius: '0',
    light: { primary: '#17324a', onPrimary: '#ffffff', accent: '#63d3a6', bg: '#f8fafb', surface: '#ffffff', surface2: '#e7edf1', tint: '#e4edf3', text: '#121c24', muted: '#4a5864', border: '#d3dde4', rule: '#121c24', link: '#1d4f78', ...VOTE_LIGHT },
    dark: { primary: '#17324a', onPrimary: '#ffffff', accent: '#63d3a6', bg: '#0b1219', surface: '#111a23', surface2: '#17222d', tint: '#13263a', text: '#edf3f7', muted: '#a6b6c3', border: '#283846', rule: '#edf3f7', link: '#8ecbf2', ...VOTE_DARK },
  },
  {
    id: 'turku', idea: 'Aurajoki, tuomiokirkko ja linna', skyline: SKYLINES.turku, rule: RULES.linna, radius: '3px',
    light: { primary: '#2c2f6e', onPrimary: '#ffffff', accent: '#e0b34a', bg: '#faf7f1', surface: '#ffffff', surface2: '#efe9de', tint: '#e9eaf4', text: '#1a1a22', muted: '#56566a', border: '#e0d9cc', rule: '#1a1a22', link: '#34398a', ...VOTE_LIGHT },
    dark: { primary: '#2c2f6e', onPrimary: '#ffffff', accent: '#e0b34a', bg: '#10121a', surface: '#171a24', surface2: '#1e222e', tint: '#1a2238', text: '#f1efe9', muted: '#b3b0a8', border: '#2f3343', rule: '#f1efe9', link: '#aeb4f2', ...VOTE_DARK },
  },
  {
    id: 'suomi', idea: 'Järvet ja metsät', skyline: SKYLINES.suomi, rule: RULES.ranta, radius: '0',
    light: { primary: '#1d4a80', onPrimary: '#ffffff', accent: '#f2efe4', bg: '#fafbfa', surface: '#ffffff', surface2: '#eaeef0', tint: '#e5ecf5', text: '#151b22', muted: '#4f5862', border: '#d6dde2', rule: '#151b22', link: '#1d4f8f', ...VOTE_LIGHT },
    dark: { primary: '#1d4a80', onPrimary: '#ffffff', accent: '#f2efe4', bg: '#0e1318', surface: '#141b22', surface2: '#1a232c', tint: '#16243a', text: '#eef1f4', muted: '#a9b3bd', border: '#2b3640', rule: '#eef1f4', link: '#9fc3f2', ...VOTE_DARK },
  },
];

// ---------------------------------------------------------------- the generator
/** Landscape: paper, accent (the zip and the drawing's light parts), drawing and rule. */
const LANDSCAPES: Record<Landscape, { idea: string; rule: Rule; accent: string; light: Pick<Colours, 'bg' | 'surface2' | 'border'>; dark: Pick<Colours, 'bg' | 'surface' | 'surface2' | 'border'> }> = {
  saaristo: { idea: 'Meri ja saaristo', rule: RULES.aallot, accent: '#9fd6e6', light: { bg: '#f8fafa', surface2: '#e8eef0', border: '#d4dde0' }, dark: { bg: '#0d1417', surface: '#131b1f', surface2: '#192329', border: '#2a3840' } },
  jarvi: { idea: 'Järvet ja rantametsät', rule: RULES.ranta, accent: '#8ec3ea', light: { bg: '#f9fafb', surface2: '#e7edf2', border: '#d4dce3' }, dark: { bg: '#0e1318', surface: '#141b22', surface2: '#1a232c', border: '#2b3640' } },
  joki: { idea: 'Jokilaakso', rule: RULES.meanderi, accent: '#8fd6c1', light: { bg: '#f8faf9', surface2: '#e6eeea', border: '#d2ddd8' }, dark: { bg: '#0d1514', surface: '#131c1b', surface2: '#192523', border: '#293835' } },
  lakeus: { idea: 'Lakeus ja ladot', rule: RULES.vako, accent: '#e9c75b', light: { bg: '#fbfaf5', surface2: '#efecdf', border: '#ded9c8' }, dark: { bg: '#14130e', surface: '#1b1a14', surface2: '#23211a', border: '#38352a' } },
  harju: { idea: 'Harju ja havumetsä', rule: RULES.kuusi, accent: '#b5d48f', light: { bg: '#f9faf6', surface2: '#e9eee3', border: '#d5dccd' }, dark: { bg: '#10140e', surface: '#161b14', surface2: '#1d241a', border: '#2f3a2a' } },
  tunturi: { idea: 'Vaarat ja tunturit', rule: RULES.vaarat, accent: '#d4ccf5', light: { bg: '#f9f9fc', surface2: '#ebebf3', border: '#d9d9e6' }, dark: { bg: '#111119', surface: '#171722', surface2: '#1e1e2b', border: '#313144' } },
};
/** Coat-of-arms colour: the field, links and tints. */
const TINCTURES: Record<Tincture, { light: Pick<Colours, 'primary' | 'link' | 'tint'>; dark: Pick<Colours, 'link' | 'tint'> }> = {
  punainen: { light: { primary: '#9b2a20', link: '#9b2a20', tint: '#f6e7e3' }, dark: { link: '#f4a393', tint: '#2c1a17' } },
  sininen: { light: { primary: '#1f4c8a', link: '#1f4c8a', tint: '#e5ecf6' }, dark: { link: '#9dc0f2', tint: '#172338' } },
  vihrea: { light: { primary: '#1e6143', link: '#1b5c3f', tint: '#e3f0e8' }, dark: { link: '#8fd8b0', tint: '#15291f' } },
  musta: { light: { primary: '#26262b', link: '#3b3b46', tint: '#ececee' }, dark: { link: '#d0d0dc', tint: '#222226' } },
};

/**
 * Every municipality other than the six: [arms colour, landscape]. Arms colours come from
 * scripts/koti-tinctures.mjs and were checked against the arms by eye (the script misreads arms
 * whose field is a metal, e.g. Turku, Pori, Pietarsaari). Landscapes are a first pass by hand, by
 * what the place is known for (coast, lake, river valley, plain, ridge, fell); review welcome.
 */
export const KOTI_PLACES: Record<string, [Tincture, Landscape]> = {
  jyvaskyla: ['sininen', 'jarvi'], kuopio: ['musta', 'jarvi'], lahti: ['musta', 'harju'], pori: ['sininen', 'saaristo'],
  joensuu: ['punainen', 'joki'], kouvola: ['musta', 'joki'], lappeenranta: ['vihrea', 'jarvi'], vaasa: ['punainen', 'saaristo'],
  hameenlinna: ['punainen', 'jarvi'], seinajoki: ['sininen', 'lakeus'], rovaniemi: ['vihrea', 'tunturi'], mikkeli: ['punainen', 'jarvi'],
  porvoo: ['sininen', 'saaristo'], salo: ['punainen', 'saaristo'], kotka: ['sininen', 'saaristo'], kokkola: ['punainen', 'saaristo'],
  hyvinkaa: ['sininen', 'harju'], jarvenpaa: ['sininen', 'jarvi'], lohja: ['sininen', 'jarvi'], nurmijarvi: ['sininen', 'harju'],
  tuusula: ['punainen', 'jarvi'], kirkkonummi: ['sininen', 'saaristo'], rauma: ['punainen', 'saaristo'], kerava: ['sininen', 'joki'],
  kaarina: ['punainen', 'saaristo'], kajaani: ['punainen', 'joki'], nokia: ['punainen', 'joki'], kangasala: ['punainen', 'harju'],
  ylojarvi: ['punainen', 'jarvi'], savonlinna: ['punainen', 'jarvi'], vihti: ['sininen', 'jarvi'], riihimaki: ['punainen', 'harju'],
  raasepori: ['vihrea', 'saaristo'], raisio: ['punainen', 'saaristo'], lempaala: ['punainen', 'jarvi'], imatra: ['punainen', 'joki'],
  raahe: ['punainen', 'saaristo'], sastamala: ['sininen', 'joki'], sipoo: ['musta', 'saaristo'], hollola: ['punainen', 'harju'],
  siilinjarvi: ['musta', 'jarvi'], pirkkala: ['punainen', 'jarvi'], mantsala: ['sininen', 'harju'], tornio: ['punainen', 'joki'],
  valkeakoski: ['punainen', 'joki'], lieto: ['punainen', 'joki'], iisalmi: ['musta', 'jarvi'], naantali: ['musta', 'saaristo'],
  mustasaari: ['punainen', 'saaristo'], kempele: ['sininen', 'lakeus'], pietarsaari: ['sininen', 'saaristo'], varkaus: ['musta', 'jarvi'],
  kurikka: ['sininen', 'lakeus'], kemi: ['sininen', 'saaristo'], hamina: ['sininen', 'saaristo'], jamsa: ['punainen', 'jarvi'],
  laukaa: ['punainen', 'jarvi'], heinola: ['sininen', 'jarvi'], aanekoski: ['sininen', 'jarvi'], pieksamaki: ['musta', 'jarvi'],
  forssa: ['sininen', 'joki'], akaa: ['punainen', 'jarvi'], janakkala: ['punainen', 'harju'], orimattila: ['punainen', 'lakeus'],
  ylivieska: ['sininen', 'joki'], loimaa: ['punainen', 'lakeus'], kontiolahti: ['musta', 'jarvi'], kauhava: ['sininen', 'lakeus'],
  kuusamo: ['punainen', 'tunturi'], parainen: ['punainen', 'saaristo'], uusikaupunki: ['sininen', 'saaristo'], loviisa: ['punainen', 'saaristo'],
  lapua: ['punainen', 'lakeus'], kankaanpaa: ['sininen', 'harju'], kauhajoki: ['sininen', 'lakeus'], ilmajoki: ['sininen', 'lakeus'],
  ulvila: ['vihrea', 'joki'], kalajoki: ['sininen', 'saaristo'], liperi: ['punainen', 'jarvi'], maarianhamina: ['sininen', 'saaristo'],
  pedersore: ['punainen', 'lakeus'], paimio: ['punainen', 'joki'], eura: ['sininen', 'jarvi'], alavus: ['sininen', 'jarvi'],
  muurame: ['punainen', 'jarvi'], nivala: ['vihrea', 'lakeus'], hameenkyro: ['sininen', 'joki'], liminka: ['sininen', 'lakeus'],
  kauniainen: ['sininen', 'harju'], sotkamo: ['sininen', 'tunturi'],
};

const NEUTRAL_LIGHT = { surface: '#ffffff', text: '#17191c', muted: '#51575f', rule: '#17191c', onPrimary: '#ffffff', ...VOTE_LIGHT };
const NEUTRAL_DARK = { text: '#eef1f3', muted: '#aab2ba', rule: '#eef1f3', onPrimary: '#ffffff', ...VOTE_DARK };

function generated(id: string, tincture: Tincture, landscape: Landscape): Koti {
  const L = LANDSCAPES[landscape], T = TINCTURES[tincture];
  const light: Colours = { ...NEUTRAL_LIGHT, ...L.light, ...T.light, accent: L.accent };
  return {
    id, idea: LANDMARKS[id]?.idea ?? L.idea, skyline: LANDMARKS[id] ?? SKYLINES[landscape], rule: L.rule, radius: '0',
    light, soft: softColours(light),
    dark: { ...NEUTRAL_DARK, ...L.dark, ...T.dark, primary: T.light.primary, accent: L.accent },
  };
}

// ---------------------------------------------------------------- the low-contrast palette
/** The mix of `from` toward `to` that is nearest `to` while still at least `min`:1 against every
 *  colour in `on` (binary search; `from` itself must pass). */
function toward(from: string, to: string, on: string[], min: number) {
  const ok = (c: string) => on.every((b) => contrast(c, b) >= min);
  if (!ok(from)) return from;
  let lo = 0, hi = 1;
  for (let i = 0; i < 20; i++) { const m = (lo + hi) / 2; if (ok(mix(from, to, m))) lo = m; else hi = m; }
  return mix(from, to, Math.floor(lo * 1000) / 1000);
}
/** The least mix of `from` toward `to` that reaches `min`:1 against `on` (`to` itself must). */
function until(from: string, to: string, on: string, min: number) {
  if (contrast(from, on) >= min) return from;
  let lo = 0, hi = 1;
  for (let i = 0; i < 20; i++) { const m = (lo + hi) / 2; if (contrast(mix(from, to, m), on) >= min) hi = m; else lo = m; }
  return mix(from, to, Math.ceil(hi * 1000) / 1000);
}
/** Low contrast: greyer paper (the light palette's surface2 toward warm grey), ink and links
 *  eased toward the paper until text sits near 7:1 and secondary text near 4.8:1 (AA is 4.5:1),
 *  a field mixed toward grey while white on it, even at 75 % opacity, stays at AA. Readers who find black on white glaring
 *  (light sensitivity, some dyslexic readers) are who it is for. */
export function softColours(c: Colours): Colours {
  const bg = mix(c.surface2, '#cfcac1', 0.32);
  const surface = mix(bg, '#ffffff', 0.38);
  const surface2 = mix(bg, c.text, 0.05);
  const tint = mix(c.tint, bg, 0.55);
  const papers = [bg, surface, surface2, tint];
  // Header text is sometimes white at 75–90 % opacity (lead, eyebrow, notes): keep even 75 % at AA.
  const fieldOk = (f: string) => contrast(mix(c.onPrimary, f, 0.25), f) >= 4.6;
  let lo = 0, hi = 1;
  for (let i = 0; i < 20; i++) { const m = (lo + hi) / 2; if (fieldOk(mix(c.primary, '#8a8a8a', m))) lo = m; else hi = m; }
  const primary = mix(c.primary, '#8a8a8a', Math.floor(lo * 1000) / 1000);
  return {
    primary, onPrimary: c.onPrimary,
    accent: until(c.accent, '#ffffff', primary, 3.2),
    bg, surface, surface2, tint,
    text: toward(c.text, bg, papers, 7.2),
    muted: toward(c.muted, bg, papers, 4.8),
    border: mix(bg, c.text, 0.14),
    rule: toward(c.rule, bg, [bg, surface], 3.6),
    link: toward(c.link, bg, papers, 4.9),
    jaa: toward('#1d6a40', bg, papers, 4.7),
    ei: toward('#a11b27', bg, papers, 4.7),
  };
}

const BY_ID = new Map<string, Koti>(CITIES.map((c) => [c.id, { ...c, soft: softColours(c.light) }]));
/** Every id with a koti stylesheet: the six cities, "suomi", and KOTI_PLACES. */
export const KOTI_IDS = [...BY_ID.keys(), ...Object.keys(KOTI_PLACES)];

// Built once per municipality: every page's layout asks (Base.astro), tens of thousands of times a build.
const MADE = new Map<string, Koti>();
export function koti(id: string | undefined): Koti {
  const own = BY_ID.get(id ?? 'suomi');
  if (own) return own;
  const place = id ? KOTI_PLACES[id] : undefined;
  if (!place) return BY_ID.get('suomi')!;
  let k = MADE.get(id!);
  if (!k) MADE.set(id!, (k = generated(id!, ...place)));
  return k;
}

// ---------------------------------------------------------------- CSS
const svgUrl = (svg: string) => `url("data:image/svg+xml,${encodeURIComponent(svg).replace(/'/g, '%27')}")`;
const short = (d: string) => d.replace(/-?\d+\.\d{2,}/g, (n) => String(+(+n).toFixed(1)));
function skylineSvg(s: { deep: string; light: string }, deep: string, light: string) {
  s = { deep: short(s.deep), light: short(s.light) };
  return `<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 600 60' width='600' height='60'><path fill='${deep}' d='${s.deep}'/><path fill='${light}' d='${s.light}'/></svg>`;
}
function groundSvg(g: { deep: string; light: string }, deep: string, light: string) {
  return skylineSvg(g, deep, light);
}
function ruleSvg(r: Rule, colour: string) {
  return `<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 ${r.w} 8' width='${r.w}' height='8'><path fill='${colour}' d='${r.d}'/></svg>`;
}

/** The field's darker shade, for the drawing: as global.css's --c-field-deep. */
export const fieldDeep = (c: Colours, dark: boolean) => mix(c.primary, '#000000', dark ? 0.3 : 0.24);

function vars(k: Koti, c: Colours, dark: boolean) {
  const deep = fieldDeep(c, dark);
  return [
    `--c-primary:${c.primary}`, `--c-on-primary:${c.onPrimary}`, `--c-accent:${c.accent}`, `--c-zip:${c.accent}`,
    `--c-bg:${c.bg}`, `--c-surface:${c.surface}`, `--c-surface2:${c.surface2}`, `--c-tint:${c.tint}`,
    `--c-text:${c.text}`, `--c-muted:${c.muted}`, `--c-border:${c.border}`, `--c-rule:${c.rule}`, `--c-link:${c.link}`,
    `--c-jaa:${c.jaa}`, `--c-ei:${c.ei}`, `--c-field-deep:${deep}`, `--radius:${k.radius}`,
    `--koti-skyline:${svgUrl(skylineSvg(k.skyline, mix(c.primary, '#000000', 0.5), c.accent))}`,
    `--koti-skyline-repeat:${k.skyline.ground ? 'no-repeat' : 'repeat-x'}`,
    `--koti-ground:${k.skyline.ground ? svgUrl(groundSvg(k.skyline.ground, mix(c.primary, '#000000', 0.5), c.accent)) : 'none'}`,
    `--koti-rule:${svgUrl(ruleSvg(k.rule, c.rule))}`, `--koti-rule-w:${k.rule.w}px`,
  ].join(';');
}

// Which palette applies (postcss.config.mjs and Base.astro set data-theme): the reader's pick from
// the header buttons (light, dark, soft), else the system (light or dark; "less contrast" picks
// soft before the first paint). Readers whose system asks for more contrast get the high-contrast
// colours of global.css instead (data-theme="contrast", set only from that system setting), so
// nothing here applies to them; without JavaScript the same holds through the media query.
// Specificity: the dark colours in global.css and the components are at most (0,4,0) after the
// theme plugin scopes them; four :root and an attribute (0,5,0) win whatever order the stylesheets
// load in.
const R4 = ':root:root:root:root';
const UNPICKED = `${R4}:not([data-theme])`;

/** The six cities' own fields where a page shows them side by side (the home page ledger). */
function cityFields(sel: string, mode: 'light' | 'dark' | 'soft') {
  return CITIES.filter((c) => c.id !== 'suomi').map((c) => {
    const k = BY_ID.get(c.id)!, f = k[mode];
    return `${sel} [data-city="${c.id}"]{--c-primary:${f.primary};--c-on-primary:${f.onPrimary};--c-accent:${f.accent};--c-zip:${f.accent};--c-field-deep:${fieldDeep(f, mode === 'dark')}}`;
  }).join('\n');
}
function block(k: Koti, mode: 'light' | 'dark' | 'soft', sel: string) {
  const scheme = mode === 'dark' ? 'dark' : 'light';
  return `${sel}{${vars(k, k[mode], mode === 'dark')};color-scheme:${scheme}}\n${cityFields(sel, mode)}\n`;
}

/** The stylesheet served at /koti/<id>.css, linked from every page of that municipality. */
export function kotiCss(id: string): string {
  const k = koti(id);
  return `/* Kotihiiri, koti theme: ${k.id}, "${k.idea}". Generated by src/lib/koti.ts. */\n`
    + `@media not (prefers-contrast: more){\n${block(k, 'light', UNPICKED)}`
    + `@media (prefers-color-scheme: dark){\n${block(k, 'dark', UNPICKED)}}\n}\n`
    + block(k, 'light', `${R4}[data-theme="light"]`)
    + block(k, 'dark', `${R4}[data-theme="dark"]`)
    + block(k, 'soft', `${R4}[data-theme="soft"]`);
}

// Overworld landmark sprites: ~30 reusable archetypes and bespoke landmarks of the six cities.
//
// Every sprite is a <g> drawn with the isometric kit (iso.ts), origin at the middle of its ground
// footprint. Animatable parts are groups with data-anim (flag, steam, window-glow, water-ripple,
// lanterns, bird, pennant, banner, clock) that overworld.css drives with stepped keyframes.

import {
  PAL, INK, box, gable, hip, cylinder, cone, dome, onion, needle, windowsL, windowsR, glowGroup, columns, pediment,
  flag, pennant, steam, bird, tree, pool, lanterns, umbrella, clock, shadow, poly, light, dark, P, g,
} from './iso';

export type SpriteFn = () => string;

const wrap = (inner: string) => inner;

// ------------------------------------------------------------------------------------- town halls

function townhall(): string {
  // Neoclassical empire town hall: two-storey block, portico with pediment, cupola and flag.
  const W = 44, D = 26, H = 20;
  const x = -W / 2, y = -D / 2;
  const win = windowsL(x, y, 0, W, D, H, 2, 7, PAL.window, { pad: 2.5 });
  const winR = windowsR(x, y, 0, W, D, H, 2, 4, PAL.window, { pad: 2.5 });
  return shadow(W, D) +
    box(x, y, 0, W, D, H, PAL.yellow, { noTop: true }) + win + winR + glowGroup(win + winR) +
    hip(x, y, H, W, D, 8, PAL.copper, 18) +
    // portico
    box(-9, D / 2, 0, 18, 4, H - 2, PAL.white, { noTop: true }) +
    columns(-8, 8, D / 2 + 4, 0, H - 3, 5) +
    pediment(-10, 10, D / 2 + 4.5, H - 2, 7, PAL.white) +
    // cupola
    box(-4, -4, H + 6, 8, 8, 6, PAL.white, { noTop: true }) + dome(0, 0, 4.6, H + 12, PAL.copper, false) +
    flag(0, 0, H + 16.5, 12);
}

function townhallModern(): string {
  // Functionalist / modern Nordic town hall: brick slab with a council-chamber wing and a flag.
  const x = -24, y = -12;
  const win = windowsL(x, y, 0, 30, 20, 26, 4, 6, PAL.window, { pad: 2 });
  const winR = windowsR(x, y, 0, 30, 20, 26, 4, 4, PAL.window, { pad: 2 });
  return shadow(48, 26) +
    box(x, y, 0, 30, 20, 26, PAL.brick, { top: light(PAL.slate, 0.3) }) + win + winR + glowGroup(win + winR) +
    box(6, -10, 0, 18, 22, 12, PAL.white, { top: light(PAL.copper, 0.25) }) +
    glowGroup(windowsL(6, -10, 0, 18, 22, 12, 1, 3, PAL.window, { tall: 0.8 })) + windowsL(6, -10, 0, 18, 22, 12, 1, 3, PAL.window, { tall: 0.8 }) +
    flag(-20, -8, 26, 13);
}

// ------------------------------------------------------------------------------------- libraries

function library(): string {
  // Modern timber-and-glass pavilion with a reading lamp glow and a skylight.
  const x = -22, y = -14, W = 44, D = 28;
  const glass = windowsL(x, y, 0, W, D, 14, 1, 6, PAL.glass, { pad: 1.5, tall: 0.85 });
  const glow = `<g data-anim="window-glow">${windowsL(x, y, 0, W, D, 14, 1, 6, PAL.glow, { pad: 1.5, tall: 0.85 })}</g>`;
  return shadow(W, D) +
    box(x, y, 0, W, D, 14, PAL.timber, { top: light(PAL.wood, 0.25) }) + glass + glow +
    windowsR(x, y, 0, W, D, 14, 1, 4, PAL.glass, { pad: 1.5, tall: 0.85 }) +
    box(x + 6, y + 4, 14, W - 12, D - 8, 9, PAL.white, { top: PAL.glass }) +
    `<g data-anim="book">${poly([[-6, -3, 23.2], [0, -5, 24.5], [0, 3, 24.5], [-6, 5, 23.2]], '#fff')}${poly([[0, -5, 24.5], [6, -3, 23.2], [6, 5, 23.2], [0, 3, 24.5]], light(PAL.glass, 0.5))}</g>`;
}

function libraryClassic(): string {
  const W = 38, D = 24, x = -W / 2, y = -D / 2;
  const win = windowsL(x, y, 0, W, D, 18, 2, 5, PAL.window, { tall: 0.7 });
  return shadow(W, D) + box(x, y, 0, W, D, 18, PAL.stone, { noTop: true }) + win + glowGroup(win) +
    windowsR(x, y, 0, W, D, 18, 2, 3) + columns(-12, 12, D / 2, 0, 16, 6) + pediment(-14, 14, D / 2 + 0.5, 16, 6) +
    hip(x, y, 18, W, D, 6, PAL.slate, 14) + dome(0, 0, 6, 22, PAL.copper);
}

// ------------------------------------------------------------------------------------- pools

function poolIndoor(): string {
  // Uimahalli: long hall with a barrel roof, glass side, wave emblem, chimney with steam.
  const W = 46, D = 26, H = 11, x = -W / 2, y = -D / 2;
  const [a0, b0] = P(x, y + D, H), [a1, b1] = P(x + W, y + D, H);
  const [c0, d0] = P(x, y, H), [c1, d1] = P(x + W, y, H);
  const bulge = 10;
  const roof = `<path d="M${a0} ${b0}L${a1} ${b1}Q${(a1 + c1) / 2 + 2} ${(b1 + d1) / 2 - bulge} ${c1} ${d1}L${c0} ${d0}Q${(a0 + c0) / 2 + 2} ${(b0 + d0) / 2 - bulge} ${a0} ${b0}Z" fill="${PAL.cobalt}" stroke="${INK}" stroke-width="1.1" stroke-linejoin="round"/>`;
  const ribs = [0.25, 0.5, 0.75].map((t) => {
    const [p0, q0] = P(x + W * t, y + D, H), [p1, q1] = P(x + W * t, y, H);
    return `<path d="M${p0} ${q0}Q${(p0 + p1) / 2 + 2} ${(q0 + q1) / 2 - bulge} ${p1} ${q1}" fill="none" stroke="${light(PAL.cobalt, 0.35)}" stroke-width="1"/>`;
  }).join('');
  const glass = windowsL(x, y, 0, W, D, H, 1, 8, PAL.glass, { pad: 1, tall: 0.8 });
  const [ex, ey] = P(x + W / 2, y + D, 6);
  const wave = `<g data-anim="water-ripple"><path d="M${ex - 6} ${ey}q1.5-2.2 3 0t3 0 3 0 3 0" fill="none" stroke="#fff" stroke-width="1.6" stroke-linecap="round"/></g>`;
  return shadow(W, D) + box(x, y, 0, W, D, H, PAL.white, { noTop: true }) + glass +
    `<g data-anim="window-glow">${windowsL(x, y, 0, W, D, H, 1, 8, PAL.glow, { pad: 1, tall: 0.8 })}</g>` +
    windowsR(x, y, 0, W, D, H, 1, 4, PAL.glass, { pad: 1, tall: 0.8 }) + roof + ribs +
    `<rect x="${ex - 8}" y="${ey - 4}" width="16" height="7" rx="3.5" fill="${PAL.cobalt}" stroke="${INK}" stroke-width=".8"/>` + wave +
    cylinder(x + W - 5, y + 4, 2.2, H, H + 13, PAL.brick) + steam(x + W - 5, y + 4, H + 14);
}

function poolOutdoor(): string {
  // Maauimala: blue basin with lanes, a diving tower and a little kiosk.
  const x = -24, y = -15;
  const deck = poly([[x - 3, y - 3, 0], [x + 51, y - 3, 0], [x + 51, y + 33, 0], [x - 3, y + 33, 0]], '#E9E3D6');
  const lanes = [1, 2, 3].map((i) => {
    const [a, b] = P(x + 2, y + i * 7.5, 0.6), [c, d] = P(x + 46, y + i * 7.5, 0.6);
    return `<path d="M${a} ${b}L${c} ${d}" stroke="#fff" stroke-width=".9" stroke-dasharray="3 2"/>`;
  }).join('');
  return shadow(54, 36) + deck + pool(x, y, 48, 30) + lanes +
    `<g data-anim="diving-board">${box(x + 40, y + 31, 0, 2, 2, 16, PAL.white)}${box(x + 32, y + 26, 16, 12, 3, 1.2, PAL.ochre)}</g>` +
    box(x - 2, y - 2, 0, 12, 9, 8, PAL.white, { noTop: true }) + gable(x - 2, y - 2, 8, 12, 9, 5, PAL.brick) +
    umbrella(x + 52, y + 8, PAL.ochre);
}

function sauna(): string {
  // Public sauna by the water: red log cabin, pier, chimney steam.
  const x = -16, y = -10;
  const water = poly([[x + 8, y + 14, 0], [x + 40, y + 14, 0], [x + 40, y + 34, 0], [x + 8, y + 34, 0]], PAL.water);
  const pier = poly([[x + 20, y + 12, 1.2], [x + 26, y + 12, 1.2], [x + 26, y + 32, 1.2], [x + 20, y + 32, 1.2]], PAL.timber);
  return shadow(34, 22) + water + `<g data-anim="water-ripple">${(() => { const [a, b] = P(x + 32, y + 26, 0); return `<ellipse cx="${a}" cy="${b}" rx="6" ry="2.6" fill="none" stroke="#fff" stroke-width="1"/>`; })()}</g>` + pier +
    box(x, y, 0, 22, 14, 9, PAL.redOchre, { noTop: true }) + windowsL(x, y, 0, 22, 14, 9, 1, 2, PAL.window, { tall: 0.5 }) +
    glowGroup(windowsL(x, y, 0, 22, 14, 9, 1, 2, PAL.window, { tall: 0.5 })) +
    gable(x, y, 9, 22, 14, 6, PAL.slate, 'x', PAL.redOchre) +
    box(x + 15, y + 3, 12, 3, 3, 6, PAL.granite) + steam(x + 16.5, y + 4.5, 19);
}

// ------------------------------------------------------------------------------------- churches

function churchStone(): string {
  // Medieval grey-stone church: nave with steep roof, west tower with spire.
  const x = -10, y = -18;
  const nave = box(x, y, 0, 18, 34, 14, PAL.stone, { noTop: true }) + gable(x, y, 14, 18, 34, 13, PAL.slate, 'y', PAL.stone);
  const tower = box(-11, 12, 0, 12, 12, 30, light(PAL.stone, 0.05), { noTop: true }) + needle(-5, 18, 13, 30, 18, PAL.copper);
  const win = windowsL(-11, 12, 0, 12, 12, 30, 2, 1, PAL.window, { tall: 0.5 });
  return shadow(24, 36) + nave + windowsR(x, y, 0, 18, 34, 14, 1, 4, PAL.window, { tall: 0.7 }) + tower + win + clock(-5, 24, 23) + bird(-5, 18, 48);
}

function churchWood(): string {
  const x = -12, y = -14;
  return shadow(24, 30) + box(x, y, 0, 18, 26, 10, PAL.redOchre, { noTop: true }) + gable(x, y, 10, 18, 26, 10, PAL.slate, 'y', PAL.redOchre) +
    windowsR(x, y, 0, 18, 26, 10, 1, 3, PAL.window, { tall: 0.6 }) +
    box(-8, 10, 0, 10, 10, 18, PAL.redOchre, { noTop: true }) + hip(-8, 10, 18, 10, 10, 6, PAL.slate) + needle(-3, 15, 4, 24, 10, PAL.slate) + bird(-3, 15, 34);
}

function cathedral(): string {
  // White neoclassical cathedral: cross plan, big drum and dome, four corner turrets.
  const s = 30, x = -s / 2, y = -s / 2;
  const turrets = [[-11, -11], [11, -11], [-11, 11], [11, 11]].map(([tx, ty]) =>
    cylinder(tx, ty, 2.6, 22, 27, PAL.white) + dome(tx, ty, 2.8, 27, PAL.copper, false)).join('');
  return shadow(s + 8, s + 8) +
    box(x, -7, 0, s, 14, 20, PAL.white, { noTop: true }) + box(-7, y, 0, 14, s, 20, PAL.white, { noTop: true }) +
    columns(-6, 6, s / 2, 0, 16, 5) + pediment(-7, 7, s / 2 + 0.3, 16, 6) +
    columns(s / 2, s / 2, 0, 0, 0, 1, PAL.white) +
    hip(x, -7, 20, s, 14, 4, light(PAL.copper, 0.1), s - 6) + hip(-7, y, 20, 14, s, 4, light(PAL.copper, 0.1), 0) +
    turrets + cylinder(0, 0, 8, 22, 32, PAL.white) + windowsL(-6, -6, 22, 12, 6, 10, 1, 4, PAL.window, { tall: 0.6 }) +
    dome(0, 0, 9.2, 32, PAL.copper) + bird(0, 0, 54);
}

function churchOnion(): string {
  const x = -12, y = -12;
  return shadow(28, 28) + box(x, y, 0, 24, 24, 16, '#B5523B', { noTop: true }) + windowsL(x, y, 0, 24, 24, 16, 1, 4, PAL.window, { tall: 0.6 }) +
    windowsR(x, y, 0, 24, 24, 16, 1, 4, PAL.window, { tall: 0.6 }) + hip(x, y, 16, 24, 24, 5, PAL.copper) +
    cylinder(0, 0, 5, 19, 28, '#B5523B') + onion(0, 0, 5.5, 28, PAL.gold) + onion(-9, 9, 3, 19, PAL.copper) + onion(9, 9, 3, 19, PAL.copper) + bird(0, 0, 44);
}

function churchModern(): string {
  return shadow(30, 26) + box(-14, -12, 0, 28, 22, 12, PAL.white, { top: light(PAL.granite, 0.4) }) +
    poly([[-14, 10, 12], [14, 10, 12], [14, 10, 18], [-14, 10, 12]], PAL.white) +
    box(10, -14, 0, 6, 6, 34, PAL.white) + windowsL(10, -14, 0, 6, 6, 34, 3, 1, PAL.window, { tall: 0.4 }) +
    `<path d="M${P(13, -8, 36)[0]} ${P(13, -8, 36)[1]}v-6m-2.5 2h5" stroke="${INK}" stroke-width="1.1"/>` + bird(13, -11, 34);
}

// ------------------------------------------------------------------------------------- fortresses

function castle(): string {
  // Medieval stone castle: keep with hip roofs, a curtain wall and round towers.
  const wall = (x: number, y: number, w: number, d: number, h: number) => box(x, y, 0, w, d, h, PAL.granite, { top: light(PAL.granite, 0.3) });
  const crenels = (x0: number, x1: number, y: number, z: number) => {
    let s = '';
    for (let x = x0; x < x1 - 1; x += 4) s += box(x, y, z, 2, 2, 2, PAL.granite);
    return s;
  };
  return shadow(52, 40) +
    wall(-26, -20, 52, 4, 10) + wall(-26, -20, 4, 40, 10) +
    box(-14, -14, 0, 34, 18, 26, PAL.white, { noTop: true }) + windowsL(-14, -14, 0, 34, 18, 26, 3, 6, PAL.window, { tall: 0.45 }) +
    windowsR(-14, -14, 0, 34, 18, 26, 3, 3, PAL.window, { tall: 0.45 }) +
    gable(-14, -14, 26, 34, 18, 9, PAL.slate, 'x', PAL.white) +
    box(-10, -10, 26, 6, 6, 12, PAL.white, { noTop: true }) + needle(-7, -7, 7, 38, 9, PAL.slate) +
    wall(-26, 16, 52, 4, 10) + crenels(-26, 26, 20, 10) + wall(22, -20, 4, 40, 10) +
    cylinder(-24, 18, 5, 0, 16, PAL.granite) + cone(-24, 18, 6, 16, 26, PAL.slate) +
    cylinder(24, 18, 5, 0, 16, PAL.granite) + cone(24, 18, 6, 16, 26, PAL.slate) +
    pennant(-24, 18, 26, 9, PAL.cobalt) + bird(-7, -7, 47);
}

function manor(): string {
  const x = -20, y = -10;
  const win = windowsL(x, y, 0, 40, 20, 16, 2, 7, PAL.window, { tall: 0.6 });
  return shadow(46, 26) + box(x, y, 0, 40, 20, 16, PAL.yellow, { noTop: true }) + win + glowGroup(win) + windowsR(x, y, 0, 40, 20, 16, 2, 3) +
    hip(x, y, 16, 40, 20, 10, PAL.redOchre, 18) + pediment(-6, 6, 10.5, 16, 5, PAL.white) + tree(-26, 14) + tree(24, 16, 'spruce');
}

// ------------------------------------------------------------------------------------- museums

function museum(): string {
  const W = 40, D = 24, x = -W / 2, y = -D / 2;
  return shadow(W, D) + box(x, y, 0, W, D, 18, PAL.stone, { noTop: true }) + windowsR(x, y, 0, W, D, 18, 1, 3, PAL.window, { tall: 0.6 }) +
    box(-10, D / 2, 0, 20, 3, 2, PAL.stone) + columns(-9, 9, D / 2 + 2, 2, 13, 6) + pediment(-11, 11, D / 2 + 2.3, 15, 6) +
    hip(x, y, 18, W, D, 6, PAL.slate, 16) +
    `<g data-anim="banner">${poly([[x + 3, y + D + 0.3, 14], [x + 7, y + D + 0.3, 14], [x + 7, y + D + 0.3, 4], [x + 5, y + D + 0.3, 6], [x + 3, y + D + 0.3, 4]], PAL.brick)}</g>`;
}

function museumArt(): string {
  // White-cube gallery pavilion with a slanted skylight and a sculpture.
  return shadow(44, 26) + box(-22, -12, 0, 30, 24, 16, PAL.white, { top: light(PAL.granite, 0.5) }) +
    poly([[-18, -8, 16], [4, -8, 16], [4, -8, 22], [-18, -8, 16]], PAL.glass) +
    box(8, -6, 0, 14, 18, 9, PAL.cobalt, { top: light(PAL.cobalt, 0.3) }) +
    windowsL(-22, -12, 0, 30, 24, 16, 1, 3, PAL.glass, { tall: 0.4 }) +
    `<g data-anim="banner">${cone(16, 18, 2.6, 0, 12, PAL.ochre)}</g>`;
}

function museumBrick(): string {
  // Industrial red-brick museum with saw-tooth roof and chimney.
  const x = -22, y = -12;
  let teeth = '';
  for (let i = 0; i < 4; i++) teeth += poly([[x + i * 11, y, 14], [x + i * 11, y + 24, 14], [x + i * 11 + 11, y + 24, 20], [x + i * 11 + 11, y, 20]], i % 2 ? dark(PAL.slate, 0.05) : PAL.slate);
  const win = windowsL(x, y, 0, 44, 24, 14, 2, 8, PAL.window, { tall: 0.6 });
  return shadow(46, 26) + box(x, y, 0, 44, 24, 14, PAL.brick, { noTop: true }) + win + glowGroup(win) + windowsR(x, y, 0, 44, 24, 14, 2, 4) + teeth +
    cylinder(16, -8, 2.8, 14, 40, PAL.brick) + steam(16, -8, 41);
}

function museumOpenAir(): string {
  const cottage = (x: number, y: number, c: string) => box(x, y, 0, 12, 9, 7, c, { noTop: true }) + gable(x, y, 7, 12, 9, 5, PAL.slate, 'x', c) + windowsL(x, y, 0, 12, 9, 7, 1, 2, PAL.window, { tall: 0.5 });
  return shadow(44, 30) + cottage(-20, -12, PAL.redOchre) + cottage(2, -14, PAL.ochre) + cottage(-8, 6, PAL.redOchre) + tree(18, 10, 'spruce') + tree(-24, 12) +
    pennant(14, -2, 0, 14, PAL.cobalt);
}

// ------------------------------------------------------------------------------------- others

function theatre(): string {
  const x = -20, y = -12;
  const win = windowsL(x, y, 0, 40, 24, 18, 2, 6, PAL.window, { tall: 0.7 });
  return shadow(42, 26) + box(x, y, 0, 40, 24, 18, PAL.plaster, { noTop: true }) + win + glowGroup(win) + windowsR(x, y, 0, 40, 24, 18, 2, 3) +
    box(-10, -8, 18, 24, 14, 10, PAL.plaster, { noTop: true }) + hip(-10, -8, 28, 24, 14, 5, PAL.copper, 10) + hip(x, y, 18, 40, 24, 3, PAL.copper, 30) +
    lanterns([x, y + 24.5, 17], [x + 40, y + 24.5, 17], 7);
}

function market(): string {
  // Kauppatori: a cluster of striped tents.
  const tent = (x: number, y: number, c: string) => box(x, y, 0, 10, 8, 5, '#fff', { noTop: true }) + gable(x, y, 5, 10, 8, 5, c, 'x', '#fff', 0.8);
  return shadow(40, 30) + tent(-18, -12, PAL.brick) + tent(-4, -14, PAL.cobalt) + tent(8, -8, PAL.ochre) + tent(-14, 2, PAL.copper) + tent(2, 6, PAL.brick) +
    lanterns([-18, -4, 10], [18, 0, 10], 6);
}

function station(): string {
  const x = -24, y = -10;
  const win = windowsL(x, y, 0, 48, 20, 14, 1, 7, PAL.window, { tall: 0.75 });
  return shadow(50, 22) + box(x, y, 0, 48, 20, 14, PAL.granite, { noTop: true }) + win + glowGroup(win) +
    hip(x, y, 14, 48, 20, 6, PAL.copper, 34) +
    box(-22, 2, 0, 8, 8, 34, PAL.granite, { noTop: true }) + hip(-22, 2, 34, 8, 8, 5, PAL.copper) + clock(-18, 10, 29, 2.6);
}

function tower(): string {
  // Observation tower: tall shaft with a disc-shaped viewing deck.
  return shadow(14, 14) + cylinder(0, 0, 3.6, 0, 60, PAL.white) + cylinder(0, 0, 9, 60, 66, PAL.granite, light(PAL.slate, 0.4)) +
    windowsL(-6, -6, 60, 12, 12, 6, 1, 4, PAL.glow, { tall: 0.5 }) + cylinder(0, 0, 1, 66, 76, PAL.white) +
    `<g data-anim="window-glow">${cylinder(0, 0, 1.4, 76, 77.5, PAL.brick)}</g>` + bird(0, 0, 78);
}

function lighthouse(): string {
  return shadow(12, 12) + cylinder(0, 0, 4.5, 0, 34, '#fff') + cylinder(0, 0, 4.6, 10, 16, PAL.brick) + cylinder(0, 0, 4.6, 24, 30, PAL.brick) +
    `<g data-anim="window-glow">${cylinder(0, 0, 3.6, 34, 40, PAL.glow)}</g>` + cone(0, 0, 4.4, 40, 46, PAL.brick);
}

function ship(): string {
  const hull = `<path d="M-26 0L24 -4L20 6L-22 8Z" fill="${PAL.white}" stroke="${INK}" stroke-width="1.1" stroke-linejoin="round"/><path d="M-24 4L22 1" stroke="${PAL.brick}" stroke-width="2"/>`;
  const masts = [-12, 0, 12].map((x) => `<path d="M${x} -2V-38" stroke="${INK}" stroke-width="1.1"/><path d="M${x - 7} -30h14M${x - 6} -20h12" stroke="${INK}" stroke-width=".8"/>`).join('');
  return `<ellipse cx="0" cy="6" rx="28" ry="5" fill="${INK}" opacity=".15"/>` + hull + masts + `<g data-anim="pennant"><path d="M0 -38l8 2-8 2Z" fill="${PAL.cobalt}"/></g>`;
}

function stadium(): string {
  return shadow(44, 34) + poly([[-22, -16, 0], [22, -16, 0], [22, 16, 0], [-22, 16, 0]], PAL.green) +
    box(-24, -18, 0, 48, 4, 10, PAL.white, { top: PAL.slate }) + box(-24, -18, 0, 4, 36, 8, PAL.white, { top: PAL.slate }) +
    box(16, -16, 0, 2, 2, 40, PAL.white) +
    `<g data-anim="window-glow">${box(14, -16, 40, 6, 2, 3, PAL.glow)}</g>`;
}

function monument(): string {
  return shadow(14, 14) + box(-6, -6, 0, 12, 12, 4, PAL.granite) + box(-3, -3, 4, 6, 6, 28, PAL.stone) + needle(0, 0, 6, 32, 5, PAL.granite) + bird(0, 0, 37);
}

function pavilion(): string {
  return shadow(30, 22) + box(-14, -10, 0, 28, 20, 10, PAL.white, { noTop: true }) + windowsL(-14, -10, 0, 28, 20, 10, 1, 4, PAL.glass, { tall: 0.7 }) +
    hip(-14, -10, 10, 28, 20, 7, PAL.cobalt, 10) + pennant(0, 0, 17, 9, PAL.ochre);
}

function diningQuarter(): string {
  // Café-and-bar vignette: awnings, umbrellas, string lights, coffee steam.
  const awning = (x: number, y: number, c: string) => box(x, y, 0, 14, 10, 12, PAL.plaster, { noTop: true }) + hip(x, y, 12, 14, 10, 4, PAL.slate, 6) +
    poly([[x, y + 10, 8], [x + 14, y + 10, 8], [x + 14, y + 14, 5], [x, y + 14, 5]], c);
  const win = windowsL(-18, -8, 0, 14, 10, 8, 1, 2, PAL.window, { tall: 0.6 }) + windowsL(2, -12, 0, 14, 10, 8, 1, 2, PAL.window, { tall: 0.6 });
  return shadow(40, 24) + awning(-18, -8, PAL.brick) + awning(2, -12, PAL.cobalt) + win + glowGroup(win) +
    umbrella(-10, 14, PAL.ochre) + umbrella(6, 10, PAL.copper) + lanterns([-18, 4, 13], [16, -1, 13], 7) + steam(-12, 12, 8);
}

function heritageArch(): string {
  return shadow(24, 10) + box(-12, -3, 0, 6, 6, 18, PAL.stone, { noTop: true }) + box(6, -3, 0, 6, 6, 18, PAL.stone, { noTop: true }) +
    box(-12, -3, 18, 24, 6, 5, PAL.stone) + pennant(0, 0, 23, 9, PAL.brick);
}

// ------------------------------------------------------------------------------------- ambient

export function sailboat(): string {
  return `<g class="ow-boat"><ellipse cx="0" cy="3" rx="11" ry="3" fill="${INK}" opacity=".12"/>` +
    `<path d="M-9 0h18l-3 4h-12Z" fill="${PAL.white}" stroke="${INK}" stroke-width=".9" stroke-linejoin="round"/>` +
    `<path d="M0 0V-17" stroke="${INK}" stroke-width=".9"/><path d="M1 -16L9 -2H1Z" fill="#fff" stroke="${INK}" stroke-width=".8" stroke-linejoin="round"/>` +
    `<path d="M-1 -13L-7 -2H-1Z" fill="${PAL.brick}" stroke="${INK}" stroke-width=".8" stroke-linejoin="round"/></g>`;
}

export function ferry(): string {
  return `<g class="ow-boat"><ellipse cx="0" cy="4" rx="16" ry="3.5" fill="${INK}" opacity=".12"/>` +
    `<path d="M-15 0h30l-4 5h-22Z" fill="${PAL.white}" stroke="${INK}" stroke-width=".9" stroke-linejoin="round"/>` +
    `<path d="M-9 0v-6h16v6" fill="${PAL.ochre}" stroke="${INK}" stroke-width=".8"/><path d="M-6 -4h3M-1 -4h3M4 -4h2" stroke="${INK}" stroke-width="1"/>` +
    `<path d="M3 -6v-5h4v5" fill="${PAL.brick}" stroke="${INK}" stroke-width=".8"/></g>`;
}

export function cloud(): string {
  return `<g class="ow-cloud"><path d="M-30 0c0-8 10-12 18-8c4-10 22-10 26 0c10-3 18 3 16 9Z" fill="#fff" opacity=".7"/></g>`;
}

// ------------------------------------------------------------------------------------- bespoke landmarks

function helsinkiCathedral(): string {
  // Tuomiokirkko on Senate Square: white Greek-cross, green central dome, four small domes, the steps.
  const steps = [0, 1, 2, 3].map((i) => box(-18 + i, 15 + i * 2, 0, 36 - i * 2, 4, 4 - i, PAL.stone, { top: light(PAL.stone, 0.3) })).join('');
  return steps + cathedral();
}

function oodi(): string {
  // Helsinki Central Library Oodi: wooden wave over a glass ground floor, white glass top.
  const x = -32, y = -12, W = 64, D = 24;
  const glass = box(x + 2, y, 0, W - 4, D, 7, PAL.glass, { noTop: true });
  const [a0, b0] = P(x, y + D, 7), [a1, b1] = P(x + W, y + D, 7);
  const [, b0t] = P(x, y + D, 18), [, b1t] = P(x + W, y + D, 18);
  const wave = `<path d="M${a0} ${b0}Q${(a0 + a1) / 2} ${(b0 + b1) / 2 + 10} ${a1} ${b1}L${a1} ${b1t}Q${(a0 + a1) / 2} ${(b0t + b1t) / 2 - 8} ${a0} ${b0t}Z" fill="${PAL.timber}" stroke="${INK}" stroke-width="1.1" stroke-linejoin="round"/>`;
  const grain = [0.3, 0.55, 0.8].map((t) => `<path d="M${a0} ${b0 + (b0t - b0) * t}Q${(a0 + a1) / 2} ${(b0 + b1) / 2 + 10 + ((b0t + b1t) / 2 - 8 - ((b0 + b1) / 2 + 10)) * t} ${a1} ${b1 + (b1t - b1) * t}" fill="none" stroke="${dark(PAL.timber, 0.18)}" stroke-width=".8"/>`).join('');
  const glow = `<g data-anim="window-glow">${windowsL(x + 2, y, 0, W - 4, D, 7, 1, 8, PAL.glow, { pad: 1, tall: 0.8 })}</g>`;
  return shadow(W, D) + glass + glow + box(x + W - 6, y, 7, 6, D, 11, PAL.timber, { noTop: true }) + wave + grain +
    box(x, y, 18, W, D, 6, '#EEF3F4', { top: '#F7F9F9' }) + windowsL(x, y, 18, W, D, 6, 1, 10, PAL.glass, { tall: 0.6 }) +
    `<g data-anim="book">${poly([[-4, -3, 24.5], [0, -5, 25.5], [0, 3, 25.5], [-4, 5, 24.5]], '#fff')}${poly([[0, -5, 25.5], [4, -3, 24.5], [4, 5, 24.5], [0, 3, 25.5]], PAL.glass)}</g>`;
}

function turkuCastle(): string {
  // Turun linna: long white keep with a steep roof and two towers, by the river mouth.
  return shadow(60, 30) +
    box(-28, -10, 0, 50, 20, 30, PAL.white, { noTop: true }) + windowsL(-28, -10, 0, 50, 20, 30, 3, 9, PAL.window, { tall: 0.4 }) +
    windowsR(-28, -10, 0, 50, 20, 30, 3, 3, PAL.window, { tall: 0.4 }) + gable(-28, -10, 30, 50, 20, 12, PAL.slate, 'x', PAL.white) +
    box(-34, -8, 0, 8, 16, 40, PAL.white, { noTop: true }) + gable(-34, -8, 40, 8, 16, 8, PAL.slate, 'y', PAL.white) +
    box(16, -6, 30, 6, 6, 14, PAL.white, { noTop: true }) + needle(19, -3, 7, 44, 10, PAL.slate) +
    pennant(19, -3, 54, 9, PAL.cobalt) + bird(-30, 0, 52);
}

function turkuCathedral(): string {
  // Turun tuomiokirkko: red-brick nave and the tall tower with its stepped spire.
  return shadow(30, 44) +
    box(-10, -22, 0, 20, 34, 18, PAL.brick, { noTop: true }) + gable(-10, -22, 18, 20, 34, 12, PAL.slate, 'y', PAL.brick) +
    windowsR(-10, -22, 0, 20, 34, 18, 1, 5, PAL.window, { tall: 0.7 }) +
    box(-8, 12, 0, 16, 14, 44, PAL.brick, { noTop: true }) + windowsL(-8, 12, 0, 16, 14, 44, 3, 1, PAL.window, { tall: 0.5 }) + clock(0, 26, 38, 3) +
    box(-6, 14, 44, 12, 10, 8, PAL.brick, { noTop: true }) + hip(-6, 14, 52, 12, 10, 4, '#3f4a44') +
    cylinder(0, 19, 3, 56, 62, '#3f4a44') + cone(0, 19, 3.5, 62, 80, '#3f4a44') + bird(0, 19, 81);
}

function nasinneula(): string {
  // Näsinneula, Tampere: slim tower, a wide disc and the needle on top.
  return shadow(14, 14) + cylinder(0, 0, 3.2, 0, 74, '#F2F2EE') + cylinder(0, 0, 10, 74, 79, '#F2F2EE', light(PAL.slate, 0.5)) +
    cylinder(0, 0, 8.5, 79, 84, PAL.slate) + `<g data-anim="window-glow">${cylinder(0, 0, 8.6, 75, 77.5, PAL.glow)}</g>` +
    cylinder(0, 0, 0.9, 84, 104, '#F2F2EE') + `<g data-anim="window-glow">${cylinder(0, 0, 1.3, 104, 105.6, PAL.brick)}</g>` + bird(0, 0, 106);
}

function tampereMills(): string {
  // Finlayson / Tammerkoski mills: long red-brick factory, saw-tooth roof, tall chimney.
  const x = -30, y = -10;
  let teeth = '';
  for (let i = 0; i < 5; i++) teeth += poly([[x + i * 12, y, 20], [x + i * 12, y + 20, 20], [x + i * 12 + 12, y + 20, 26], [x + i * 12 + 12, y, 26]], i % 2 ? dark(PAL.slate, 0.05) : PAL.slate);
  const win = windowsL(x, y, 0, 60, 20, 20, 3, 10, PAL.window, { tall: 0.6 });
  return shadow(64, 24) + box(x, y, 0, 60, 20, 20, PAL.brick, { noTop: true }) + win + glowGroup(win) + teeth +
    cylinder(22, -8, 3.2, 20, 62, PAL.brick) + steam(22, -8, 63);
}

function ouluToripolliisi(): string {
  // Oulu market square: the Toripolliisi statue in front of the market hall.
  const hall = box(-24, -18, 0, 36, 20, 16, PAL.brick, { noTop: true }) + hip(-24, -18, 16, 36, 20, 8, PAL.copper, 18) +
    windowsL(-24, -18, 0, 36, 20, 16, 1, 5, PAL.window, { tall: 0.6 }) + glowGroup(windowsL(-24, -18, 0, 36, 20, 16, 1, 5, PAL.window, { tall: 0.6 })) +
    box(-8, -10, 24, 4, 4, 6, PAL.white) + needle(-6, -8, 5, 30, 6, PAL.copper);
  const [a, b] = P(14, 12, 0);
  const cop = `<g data-anim="poke-salute"><ellipse cx="${a}" cy="${b + 1}" rx="6" ry="2.5" fill="${INK}" opacity=".18"/>` +
    `<path d="M${a - 3} ${b}v-10h6v10Z" fill="${PAL.slate}" stroke="${INK}" stroke-width=".9"/>` +
    `<path d="M${a - 4} ${b - 10}q4-14 8 0Z" fill="${PAL.slate}" stroke="${INK}" stroke-width=".9"/>` +
    `<circle cx="${a}" cy="${b - 16}" r="3.4" fill="#E9C9A8" stroke="${INK}" stroke-width=".9"/>` +
    `<path d="M${a - 4} ${b - 18}h8l-1-3h-6Z" fill="${INK}"/></g>`;
  return shadow(44, 30) + hall + umbrella(-16, 12, PAL.brick) + umbrella(-4, 16, PAL.ochre) + cop;
}

function heureka(): string {
  // Heureka science centre, Vantaa: a big sphere beside a slanted hall.
  const [a, b] = P(14, 6, 0);
  const sphere = `<circle cx="${a}" cy="${b - 14}" r="14" fill="#C9D3D9" stroke="${INK}" stroke-width="1.1"/>` +
    `<path d="M${a + 2} ${b - 28}a14 14 0 0 1 0 28a16 16 0 0 0 0-28Z" fill="${dark('#C9D3D9', 0.18)}"/>` +
    `<path d="M${a - 14} ${b - 14}h28M${a} ${b - 28}v28M${a - 12} ${b - 21}q12 4 24 0M${a - 12} ${b - 7}q12-4 24 0" fill="none" stroke="${INK}" stroke-width=".5" opacity=".6"/>`;
  return shadow(56, 30) + box(-28, -14, 0, 34, 22, 14, PAL.white, { top: light(PAL.cobalt, 0.5) }) +
    windowsL(-28, -14, 0, 34, 22, 14, 1, 5, PAL.glass, { tall: 0.7 }) + poly([[-28, 8, 14], [6, 8, 14], [6, 8, 22], [-28, 8, 14]], PAL.cobalt) + sphere;
}

function otaniemi(): string {
  // Aalto's Otaniemi main building, Espoo: the stepped fan of the auditorium in red brick.
  let fan = '';
  for (let i = 0; i < 5; i++) fan += box(-6 + i * 4, -14 + i * 2, 0, 12, 24 - i * 4, 10 + i * 4, i % 2 ? PAL.brick : light(PAL.brick, 0.08), { top: light(PAL.white, 0.0) });
  return shadow(48, 32) + box(-26, -6, 0, 22, 20, 14, PAL.brick, { top: light(PAL.slate, 0.4) }) +
    windowsL(-26, -6, 0, 22, 20, 14, 2, 5, PAL.window, { tall: 0.6 }) + glowGroup(windowsL(-26, -6, 0, 22, 20, 14, 2, 5, PAL.window, { tall: 0.6 })) + fan + bird(10, -6, 28);
}

function tapiolaTower(): string {
  // Tapiola central tower (Keskustorni), Espoo, with its neon top.
  return shadow(20, 16) + box(-8, -6, 0, 16, 12, 52, PAL.white, { top: PAL.slate }) +
    windowsL(-8, -6, 0, 16, 12, 52, 10, 3, PAL.window, { tall: 0.5 }) + windowsR(-8, -6, 0, 16, 12, 52, 10, 2, PAL.window, { tall: 0.5 }) +
    `<g data-anim="window-glow">${box(-8, -6, 52, 16, 12, 4, PAL.cobalt)}</g>` + flag(0, 0, 56, 10) + pool(-24, 6, 14, 12);
}

// ------------------------------------------------------------------------------------- registry

export const SPRITES: Record<string, SpriteFn> = {
  townhall, townhall_modern: townhallModern,
  library, library_classic: libraryClassic,
  pool_indoor: poolIndoor, pool_outdoor: poolOutdoor, sauna,
  church_stone: churchStone, church_wood: churchWood, cathedral, church_onion: churchOnion, church_modern: churchModern,
  castle, manor,
  museum, museum_art: museumArt, museum_brick: museumBrick, museum_openair: museumOpenAir,
  theatre, market, station, tower, lighthouse, ship, stadium, monument, pavilion,
  dining_quarter: diningQuarter, heritage_arch: heritageArch,
  // Bespoke landmarks (config: site/src/data/overworld-landmarks.json).
  landmark_helsinki_cathedral: helsinkiCathedral, landmark_oodi: oodi,
  landmark_turku_castle: turkuCastle, landmark_turku_cathedral: turkuCathedral,
  landmark_nasinneula: nasinneula, landmark_tampere_mills: tampereMills,
  landmark_oulu_toripolliisi: ouluToripolliisi, landmark_heureka: heureka,
  landmark_otaniemi: otaniemi, landmark_tapiola_tower: tapiolaTower,
};

export const AMBIENT: Record<string, SpriteFn> = { sailboat, ferry, cloud };

const memo = new Map<string, string>();
/** SVG of a sprite (memoized); unknown names fall back to the generic pavilion. */
export function sprite(name: string): string {
  if (!memo.has(name)) memo.set(name, wrap((SPRITES[name] ?? pavilion)()));
  return memo.get(name)!;
}

/** Small round tree clusters for the base map, drawn once per city as a <symbol>. */
export const TREE_STAMPS = {
  birch: tree(0, 0, 'birch', 0.9),
  spruce: tree(0, 0, 'spruce', 0.9),
};

export { g };

// Isometric drawing kit for the overworld landmarks (docs/overworld-architecture.md, "Sprites").
//
// Every sprite is drawn on the same 30° isometric grid with the same ink, stroke and top-left light,
// so archetypes and bespoke landmarks read as one set. World axes: x runs to the lower right, y to the
// lower left, z up; one unit is one sprite pixel at 1×. The sprite's origin (0, 0, 0) is the middle
// of its ground footprint, which is placed on the landmark's map position.

export const INK = '#24303C';
export const SW = 1.1; // stroke width in sprite units
const C = Math.cos(Math.PI / 6);
const S = 0.5;

export type V3 = [number, number, number];

export const P = (x: number, y: number, z: number): [number, number] => [(x - y) * C, (x + y) * S - z];

const f = (n: number) => (Math.round(n * 10) / 10).toString();
const pt = (x: number, y: number, z: number) => { const [a, b] = P(x, y, z); return `${f(a)} ${f(b)}`; };

// ------------------------------------------------------------------------------------------- colour

function hex(c: string): [number, number, number] {
  let h = c.replace('#', '');
  if (h.length === 3) h = h.split('').map((ch) => ch + ch).join('');
  return [0, 2, 4].map((i) => parseInt(h.slice(i, i + 2), 16)) as [number, number, number];
}
function toHex(rgb: number[]): string {
  return '#' + rgb.map((v) => Math.max(0, Math.min(255, Math.round(v))).toString(16).padStart(2, '0')).join('');
}
export function mix(a: string, b: string, t: number): string {
  const x = hex(a), y = hex(b);
  return toHex(x.map((v, i) => v + (y[i] - v) * t));
}
export const light = (c: string, t = 0.14) => mix(c, '#ffffff', t);
export const dark = (c: string, t = 0.2) => mix(c, '#1b2530', t);

/** The Nordic print palette (Kotihiiri overworld plan §2). */
export const PAL = {
  ink: INK,
  white: '#F6F1E6',
  plaster: '#EFE6D2',
  stone: '#D9D1C0',
  granite: '#BDB6A8',
  brick: '#C86D51',
  redOchre: '#A84E3A',
  ochre: '#D9A441',
  yellow: '#E7C46A',
  copper: '#5B9A8B',
  cobalt: '#4A6FA5',
  slate: '#5E6B78',
  roof: '#6B5E57',
  wood: '#B98A5E',
  timber: '#C9A273',
  glass: '#A9D2DC',
  water: '#7FB9C8',
  green: '#8DB383',
  pine: '#5F8F6A',
  gold: '#E0B34A',
  canvas: '#F2EBDD',
  window: '#3C4A57',
  glow: '#FFD27A',
};

// ------------------------------------------------------------------------------------------- shapes

const stroke = `stroke="${INK}" stroke-width="${SW}" stroke-linejoin="round"`;

export function poly(points: V3[], fill: string, extra = ''): string {
  return `<path d="M${points.map((p) => pt(...p)).join('L')}Z" fill="${fill}" ${stroke}${extra ? ' ' + extra : ''}/>`;
}

/** A soft ground-contact shadow under a footprint w × d (centred on the origin). */
export function shadow(w: number, d: number, off = 0): string {
  const [cx, cy] = P(off, off, 0);
  const rx = ((w + d) / 2) * C * 0.82 + 3;
  const ry = ((w + d) / 2) * S * 0.82 + 2;
  return `<ellipse class="ow-shadow" cx="${f(cx + 3)}" cy="${f(cy + 2)}" rx="${f(rx)}" ry="${f(ry)}" fill="#24303C" opacity=".13"/>`;
}

/** Axis-aligned box from (x, y, z), size w × d × h. Lit left face, darker right face. */
export function box(x: number, y: number, z: number, w: number, d: number, h: number, color: string, opts: { top?: string; noTop?: boolean } = {}): string {
  const left = poly([[x, y + d, z], [x + w, y + d, z], [x + w, y + d, z + h], [x, y + d, z + h]], color);
  const right = poly([[x + w, y, z], [x + w, y + d, z], [x + w, y + d, z + h], [x + w, y, z + h]], dark(color, 0.18));
  const top = opts.noTop ? '' : poly([[x, y, z + h], [x + w, y, z + h], [x + w, y + d, z + h], [x, y + d, z + h]], opts.top ?? light(color, 0.18));
  return left + right + top;
}

/** Gable roof over the box (x, y, z, w, d); ridge along x (`axis` 'x') or y. `over` = eave overhang. */
export function gable(x: number, y: number, z: number, w: number, d: number, rh: number, color: string, axis: 'x' | 'y' = 'x', wall?: string, over = 1.5): string {
  const g = wall ?? PAL.plaster;
  if (axis === 'x') {
    const ym = y + d / 2;
    const back = poly([[x - over, y - over, z], [x + w + over, y - over, z], [x + w + over, ym, z + rh], [x - over, ym, z + rh]], dark(color, 0.12));
    const end = poly([[x + w, y, z], [x + w, y + d, z], [x + w, ym, z + rh]], dark(g, 0.18));
    const front = poly([[x - over, y + d + over, z], [x + w + over, y + d + over, z], [x + w + over, ym, z + rh], [x - over, ym, z + rh]], color);
    return back + end + front;
  }
  const xm = x + w / 2;
  const back = poly([[x - over, y - over, z], [x - over, y + d + over, z], [xm, y + d + over, z + rh], [xm, y - over, z + rh]], light(color, 0.06));
  const end = poly([[x, y + d, z], [x + w, y + d, z], [xm, y + d, z + rh]], g);
  const front = poly([[x + w + over, y - over, z], [x + w + over, y + d + over, z], [xm, y + d + over, z + rh], [xm, y - over, z + rh]], dark(color, 0.14));
  return back + end + front;
}

/** Hipped or pyramid roof over (x, y, z, w, d), apex height rh; `ridge` > 0 makes a hip ridge along x. */
export function hip(x: number, y: number, z: number, w: number, d: number, rh: number, color: string, ridge = 0, over = 1.2): string {
  const x0 = x - over, y0 = y - over, x1 = x + w + over, y1 = y + d + over;
  const cx = x + w / 2, cy = y + d / 2;
  const a: V3 = [cx - ridge / 2, cy, z + rh], b: V3 = [cx + ridge / 2, cy, z + rh];
  const back1 = poly([[x0, y0, z], [x1, y0, z], b, a], dark(color, 0.1));
  const back2 = poly([[x0, y0, z], [x0, y1, z], a], light(color, 0.05));
  const front1 = poly([[x0, y1, z], [x1, y1, z], b, a], color);
  const front2 = poly([[x1, y0, z], [x1, y1, z], b], dark(color, 0.18));
  return back1 + back2 + front1 + front2;
}

/** Vertical cylinder centred on (cx, cy), from z0 to z1. */
export function cylinder(cx: number, cy: number, r: number, z0: number, z1: number, color: string, topColor?: string): string {
  const [sx, sy0] = P(cx, cy, z0);
  const [, sy1] = P(cx, cy, z1);
  const rx = r * C * Math.SQRT2, ry = r * S * Math.SQRT2;
  const leftHalf = `<path d="M${f(sx - rx)} ${f(sy1)}L${f(sx - rx)} ${f(sy0)}A${f(rx)} ${f(ry)} 0 0 0 ${f(sx)} ${f(sy0 + ry)}L${f(sx)} ${f(sy1 + ry)}Z" fill="${color}"/>`;
  const rightHalf = `<path d="M${f(sx)} ${f(sy1 + ry)}L${f(sx)} ${f(sy0 + ry)}A${f(rx)} ${f(ry)} 0 0 0 ${f(sx + rx)} ${f(sy0)}L${f(sx + rx)} ${f(sy1)}Z" fill="${dark(color, 0.18)}"/>`;
  const outline = `<path d="M${f(sx - rx)} ${f(sy1)}L${f(sx - rx)} ${f(sy0)}A${f(rx)} ${f(ry)} 0 0 0 ${f(sx + rx)} ${f(sy0)}L${f(sx + rx)} ${f(sy1)}" fill="none" ${stroke}/>`;
  const top = `<ellipse cx="${f(sx)}" cy="${f(sy1)}" rx="${f(rx)}" ry="${f(ry)}" fill="${topColor ?? light(color, 0.2)}" ${stroke}/>`;
  return leftHalf + rightHalf + outline + top;
}

/** Cone (spire, turret roof) on a circle of radius r at z0, apex at z1. */
export function cone(cx: number, cy: number, r: number, z0: number, z1: number, color: string): string {
  const [sx, sy0] = P(cx, cy, z0);
  const [, sy1] = P(cx, cy, z1);
  const rx = r * C * Math.SQRT2, ry = r * S * Math.SQRT2;
  const l = `<path d="M${f(sx)} ${f(sy1)}L${f(sx - rx)} ${f(sy0)}A${f(rx)} ${f(ry)} 0 0 0 ${f(sx)} ${f(sy0 + ry)}Z" fill="${color}"/>`;
  const rr = `<path d="M${f(sx)} ${f(sy1)}L${f(sx)} ${f(sy0 + ry)}A${f(rx)} ${f(ry)} 0 0 0 ${f(sx + rx)} ${f(sy0)}Z" fill="${dark(color, 0.2)}"/>`;
  const o = `<path d="M${f(sx - rx)} ${f(sy0)}L${f(sx)} ${f(sy1)}L${f(sx + rx)} ${f(sy0)}A${f(rx)} ${f(ry)} 0 0 1 ${f(sx - rx)} ${f(sy0)}" fill="none" ${stroke}/>`;
  return l + rr + o;
}

/** Square spire (four-sided needle) on a w × w base at z0. */
export function needle(cx: number, cy: number, w: number, z0: number, h: number, color: string): string {
  const x = cx - w / 2, y = cy - w / 2;
  return hip(x, y, z0, w, w, h, color, 0, 0.4);
}

/** Dome of radius r on a drum top at (cx, cy, z0). Optional lantern on top. */
export function dome(cx: number, cy: number, r: number, z0: number, color: string, lantern = true): string {
  const [sx, sy] = P(cx, cy, z0);
  const rx = r * C * Math.SQRT2, ry = r * S * Math.SQRT2;
  const h = r * 1.05;
  const shape = `M${f(sx - rx)} ${f(sy)}C${f(sx - rx)} ${f(sy - h * 0.75)} ${f(sx - rx * 0.55)} ${f(sy - h)} ${f(sx)} ${f(sy - h)}C${f(sx + rx * 0.55)} ${f(sy - h)} ${f(sx + rx)} ${f(sy - h * 0.75)} ${f(sx + rx)} ${f(sy)}A${f(rx)} ${f(ry)} 0 0 1 ${f(sx - rx)} ${f(sy)}Z`;
  const shade = `M${f(sx + rx * 0.15)} ${f(sy - h)}C${f(sx + rx * 0.6)} ${f(sy - h)} ${f(sx + rx)} ${f(sy - h * 0.75)} ${f(sx + rx)} ${f(sy)}A${f(rx)} ${f(ry)} 0 0 1 ${f(sx + rx * 0.1)} ${f(sy + ry)}C${f(sx + rx * 0.45)} ${f(sy - h * 0.3)} ${f(sx + rx * 0.4)} ${f(sy - h * 0.8)} ${f(sx + rx * 0.15)} ${f(sy - h)}Z`;
  const hi = `<path d="M${f(sx - rx * 0.62)} ${f(sy - h * 0.35)}C${f(sx - rx * 0.6)} ${f(sy - h * 0.7)} ${f(sx - rx * 0.35)} ${f(sy - h * 0.86)} ${f(sx - rx * 0.1)} ${f(sy - h * 0.9)}" fill="none" stroke="#fff" stroke-opacity=".45" stroke-width="1.4" stroke-linecap="round"/>`;
  let out = `<path d="${shape}" fill="${color}"/><path d="${shade}" fill="${dark(color, 0.18)}"/>${hi}<path d="${shape}" fill="none" ${stroke}/>`;
  if (lantern) {
    out += cylinder(cx, cy, r * 0.18, z0 + h - 1, z0 + h + r * 0.35, light(color, 0.05));
    out += cone(cx, cy, r * 0.2, z0 + h + r * 0.35, z0 + h + r * 0.62, color);
  }
  return out;
}

/** Onion dome (Orthodox) at (cx, cy, z0). */
export function onion(cx: number, cy: number, r: number, z0: number, color: string): string {
  const [sx, sy] = P(cx, cy, z0);
  const w = r * 1.25;
  const d = `M${f(sx - w * 0.55)} ${f(sy)}C${f(sx - w * 1.25)} ${f(sy - r * 0.9)} ${f(sx - w * 0.2)} ${f(sy - r * 1.4)} ${f(sx)} ${f(sy - r * 2.1)}C${f(sx + w * 0.2)} ${f(sy - r * 1.4)} ${f(sx + w * 1.25)} ${f(sy - r * 0.9)} ${f(sx + w * 0.55)} ${f(sy)}Z`;
  const half = `M${f(sx)} ${f(sy - r * 2.1)}C${f(sx + w * 0.2)} ${f(sy - r * 1.4)} ${f(sx + w * 1.25)} ${f(sy - r * 0.9)} ${f(sx + w * 0.55)} ${f(sy)}L${f(sx)} ${f(sy)}Z`;
  const cross = `<path d="M${f(sx)} ${f(sy - r * 2.1)}v${f(-r * 0.9)}M${f(sx - r * 0.3)} ${f(sy - r * 2.65)}h${f(r * 0.6)}" stroke="${PAL.gold}" stroke-width="1.3" stroke-linecap="round"/>`;
  return `<path d="${d}" fill="${color}"/><path d="${half}" fill="${dark(color, 0.18)}"/><path d="${d}" fill="none" ${stroke}/>${cross}`;
}

// ------------------------------------------------------------------------------------------- details

/** Windows on the lit (y + d) face of a box: rows × cols small panes. */
export function windowsL(x: number, y: number, z: number, w: number, d: number, h: number, rows: number, cols: number, color = PAL.window, opts: { pad?: number; tall?: number } = {}): string {
  const pad = opts.pad ?? 2;
  const cw = (w - pad * 2) / cols, rh = (h - pad * 2) / rows;
  const ww = cw * 0.5, wh = rh * (opts.tall ?? 0.55);
  let out = '';
  for (let r = 0; r < rows; r++) for (let c = 0; c < cols; c++) {
    const x0 = x + pad + c * cw + (cw - ww) / 2, z0 = z + pad + r * rh + (rh - wh) / 2;
    out += `<path d="M${pt(x0, y + d, z0)}L${pt(x0 + ww, y + d, z0)}L${pt(x0 + ww, y + d, z0 + wh)}L${pt(x0, y + d, z0 + wh)}Z" fill="${color}"/>`;
  }
  return out;
}

/** Windows on the shaded (x + w) face of a box. */
export function windowsR(x: number, y: number, z: number, w: number, d: number, h: number, rows: number, cols: number, color = PAL.window, opts: { pad?: number; tall?: number } = {}): string {
  const pad = opts.pad ?? 2;
  const cw = (d - pad * 2) / cols, rh = (h - pad * 2) / rows;
  const ww = cw * 0.5, wh = rh * (opts.tall ?? 0.55);
  let out = '';
  for (let r = 0; r < rows; r++) for (let c = 0; c < cols; c++) {
    const y0 = y + pad + c * cw + (cw - ww) / 2, z0 = z + pad + r * rh + (rh - wh) / 2;
    out += `<path d="M${pt(x + w, y0, z0)}L${pt(x + w, y0 + ww, z0)}L${pt(x + w, y0 + ww, z0 + wh)}L${pt(x + w, y0, z0 + wh)}Z" fill="${dark(color, 0.1)}"/>`;
  }
  return out;
}

/** A lit-window group (`data-anim="window-glow"`), drawn over the dark panes, invisible until lit. */
export const glowGroup = (inner: string) => `<g data-anim="window-glow">${inner.replaceAll(PAL.window, PAL.glow).replaceAll(dark(PAL.window, 0.1), PAL.glow)}</g>`;

/** Columns (portico) along the lit face between x0 and x1 at y. */
export function columns(x0: number, x1: number, y: number, z: number, h: number, n: number, color = PAL.white): string {
  let out = '';
  for (let i = 0; i < n; i++) {
    const x = x0 + ((x1 - x0) * i) / (n - 1);
    const [a, b] = P(x, y, z), [, c] = P(x, y, z + h);
    out += `<path d="M${f(a - 1.1)} ${f(b)}L${f(a - 1.1)} ${f(c)}L${f(a + 1.1)} ${f(c)}L${f(a + 1.1)} ${f(b)}Z" fill="${color}" stroke="${INK}" stroke-width=".7"/>`;
  }
  return out;
}

/** Pediment (triangle) on the lit face. */
export function pediment(x0: number, x1: number, y: number, z: number, h: number, color = PAL.white): string {
  return poly([[x0, y, z], [x1, y, z], [(x0 + x1) / 2, y, z + h]], color);
}

/** Flag on a pole at (x, y, z); `data-anim="flag"` ripples it. */
export function flag(x: number, y: number, z: number, h = 14, color = '#fff', cross = '#2f5ea8'): string {
  const [a, b] = P(x, y, z), [, top] = P(x, y, z + h);
  const fw = 9, fh = 6;
  const fy = top;
  return `<path d="M${f(a)} ${f(b)}V${f(top - 1)}" stroke="${INK}" stroke-width="1"/>` +
    `<g data-anim="flag" style="transform-origin:${f(a)}px ${f(fy + fh / 2)}px">` +
    `<path d="M${f(a)} ${f(fy)}h${fw}v${fh}h${-fw}Z" fill="${color}" stroke="${INK}" stroke-width=".7"/>` +
    `<path d="M${f(a + 3)} ${f(fy)}v${fh}M${f(a)} ${f(fy + fh / 2)}h${fw}" stroke="${cross}" stroke-width="1.6"/>` +
    `</g>`;
}

/** Pennant (triangle flag) for heritage buildings. */
export function pennant(x: number, y: number, z: number, h = 10, color = PAL.brick): string {
  const [a, b] = P(x, y, z), [, top] = P(x, y, z + h);
  return `<path d="M${f(a)} ${f(b)}V${f(top)}" stroke="${INK}" stroke-width=".9"/>` +
    `<g data-anim="pennant" style="transform-origin:${f(a)}px ${f(top + 2)}px"><path d="M${f(a)} ${f(top)}l9 2.4-9 2.4Z" fill="${color}" stroke="${INK}" stroke-width=".6"/></g>`;
}

/** Steam puffs rising from (x, y, z): three circles stepped by CSS (`data-anim="steam"`). */
export function steam(x: number, y: number, z: number): string {
  const [a, b] = P(x, y, z);
  return `<g data-anim="steam">` +
    [0, 1, 2].map((i) => `<circle class="puff p${i}" cx="${f(a + (i % 2 ? 2 : -1))}" cy="${f(b - 4 - i * 6)}" r="${2.6 + i * 0.9}" fill="#fff" stroke="${INK}" stroke-width=".6" opacity=".9"/>`).join('') +
    `</g>`;
}

/** A small bird that perches at (x, y, z) and hops off now and then (`data-anim="bird"`). */
export function bird(x: number, y: number, z: number): string {
  const [a, b] = P(x, y, z);
  return `<g data-anim="bird"><path d="M${f(a - 2.5)} ${f(b - 1.5)}q1.4-1.6 2.5 0q1.1-1.6 2.5 0" fill="none" stroke="${INK}" stroke-width="1" stroke-linecap="round"/></g>`;
}

/** Round deciduous tree or spruce at (x, y). */
export function tree(x: number, y: number, kind: 'birch' | 'spruce' = 'birch', s = 1): string {
  const [a, b] = P(x, y, 0);
  if (kind === 'spruce') {
    return `<ellipse cx="${f(a + 1)}" cy="${f(b + 1)}" rx="${f(4 * s)}" ry="${f(2 * s)}" fill="${INK}" opacity=".15"/>` +
      `<path d="M${f(a)} ${f(b - 15 * s)}l${f(4.5 * s)} ${f(9 * s)}h${f(-2 * s)}l${f(3 * s)} ${f(6 * s)}h${f(-11 * s)}l${f(3 * s)} ${f(-6 * s)}h${f(-2 * s)}Z" fill="${PAL.pine}" stroke="${INK}" stroke-width=".8" stroke-linejoin="round"/>`;
  }
  return `<ellipse cx="${f(a + 1)}" cy="${f(b + 1)}" rx="${f(4.5 * s)}" ry="${f(2.2 * s)}" fill="${INK}" opacity=".15"/>` +
    `<path d="M${f(a)} ${f(b)}v${f(-6 * s)}" stroke="${INK}" stroke-width="1"/>` +
    `<circle cx="${f(a)}" cy="${f(b - 9 * s)}" r="${f(5 * s)}" fill="${PAL.green}" stroke="${INK}" stroke-width=".8"/>` +
    `<path d="M${f(a + 1)} ${f(b - 13 * s)}a${f(4 * s)} ${f(4 * s)} 0 0 1 ${f(3 * s)} ${f(4 * s)}" fill="none" stroke="${dark(PAL.green, 0.25)}" stroke-width="1.2"/>`;
}

/** Water surface polygon on the ground with a ripple group. */
export function pool(x: number, y: number, w: number, d: number, z = 0.5): string {
  const water = poly([[x, y, z], [x + w, y, z], [x + w, y + d, z], [x, y + d, z]], PAL.water);
  const [a, b] = P(x + w / 2, y + d / 2, z);
  const ripple = `<g data-anim="water-ripple"><path d="M${f(a - 8)} ${f(b)}q2-1.6 4 0t4 0 4 0 4 0" fill="none" stroke="#fff" stroke-width="1.1" stroke-linecap="round"/></g>`;
  return water + ripple;
}

/** String of lantern bulbs between two points (`data-anim="lanterns"`, each bulb its own phase). */
export function lanterns(a: V3, b: V3, n = 5, colors = [PAL.glow, '#F59E7A', '#FFE7A3']): string {
  const [x0, y0] = P(...a), [x1, y1] = P(...b);
  const mx = (x0 + x1) / 2, my = (y0 + y1) / 2 + 3;
  let out = `<path d="M${f(x0)} ${f(y0)}Q${f(mx)} ${f(my + 3)} ${f(x1)} ${f(y1)}" fill="none" stroke="${INK}" stroke-width=".6"/><g data-anim="lanterns">`;
  for (let i = 1; i <= n; i++) {
    const t = i / (n + 1);
    const x = (1 - t) * (1 - t) * x0 + 2 * (1 - t) * t * mx + t * t * x1;
    const y = (1 - t) * (1 - t) * y0 + 2 * (1 - t) * t * (my + 3) + t * t * y1;
    out += `<circle class="bulb b${i % 4}" cx="${f(x)}" cy="${f(y + 1.4)}" r="1.5" fill="${colors[i % colors.length]}" stroke="${INK}" stroke-width=".4"/>`;
  }
  return out + '</g>';
}

/** Market or café umbrella at (x, y). */
export function umbrella(x: number, y: number, color: string): string {
  const [a, b] = P(x, y, 0);
  return `<path d="M${f(a)} ${f(b)}v-9" stroke="${INK}" stroke-width=".9"/>` +
    `<path d="M${f(a - 7)} ${f(b - 8)}Q${f(a)} ${f(b - 16)} ${f(a + 7)} ${f(b - 8)}Z" fill="${color}" stroke="${INK}" stroke-width=".8" stroke-linejoin="round"/>` +
    `<path d="M${f(a)} ${f(b - 12)}L${f(a + 7)} ${f(b - 8)}Q${f(a + 3)} ${f(b - 13.5)} ${f(a)} ${f(b - 12)}Z" fill="${dark(color, 0.2)}"/>`;
}

/** Clock face on the lit face of a tower. */
export function clock(x: number, y: number, z: number, r = 2.6): string {
  const [a, b] = P(x, y, z);
  return `<g data-anim="clock"><ellipse cx="${f(a)}" cy="${f(b)}" rx="${f(r)}" ry="${f(r * 1.1)}" fill="#fff" stroke="${INK}" stroke-width=".7"/><path class="hand" d="M${f(a)} ${f(b)}v${f(-r * 0.75)}" stroke="${INK}" stroke-width=".7" style="transform-origin:${f(a)}px ${f(b)}px"/></g>`;
}

export const g = (anim: string | null, inner: string, extra = '') => anim ? `<g data-anim="${anim}"${extra}>${inner}</g>` : `<g${extra}>${inner}</g>`;

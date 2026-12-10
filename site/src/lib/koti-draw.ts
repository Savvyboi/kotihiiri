// Drawing helpers for the koti theme's header scenes (src/lib/koti.ts, koti-landmarks.ts). Each
// returns SVG path data in a 600 × 60 box, y down, ground near y 50.
// Drawings are built from a few shapes so they stay small and readable. `deep` is drawn in a darker
// shade of the field, `light` in the accent colour. They sit in the bottom band of the page header,
// below the text, and are decorative (CSS backgrounds, never read out).
/** A city's drawing is one 600 px picture with `ground`, a repeating strip of land and water,
 * carrying it across wide screens; a landscape repeats as a whole. */
export interface Skyline { deep: string; light: string; ground?: { deep: string; light: string } }
export interface Rule { w: number; d: string; fill: boolean }

export const R = (x: number, y: number, w: number, h: number) => `M${x} ${y}h${w}v${h}h${-w}z`;
export const dome = (cx: number, y: number, r: number) => `M${cx - r} ${y}a${r} ${r} 0 0 1 ${2 * r} 0z`;
export const tri = (x: number, base: number, w: number, h: number) => `M${x} ${base}l${w / 2} ${-h}l${w / 2} ${h}z`;
/** A spruce: three stacked triangles on a trunk. */
export const spruce = (x: number, base: number, h: number) => {
  const w = h * 0.5;
  return [tri(x - w / 2, base - h * 0.12, w, h * 0.45), tri(x - w * 0.4, base - h * 0.42, w * 0.8, h * 0.4), tri(x - w * 0.28, base - h * 0.68, w * 0.56, h * 0.32), R(x - 1, base - h * 0.14, 2, h * 0.14)].join('');
};
/** A band of spruces from x0 to x1, heights hMin…hMax, every `step` px; the same every build. */
export const forest = (x0: number, x1: number, base: number, hMin: number, hMax: number, step: number, seed: number) => {
  let r = seed * 7919, out = '';
  for (let x = x0 + step / 2; x < x1; x += step) {
    r = (r * 16807) % 2147483647;
    out += spruce(Math.round(x), base, hMin + (r % 1000) / 1000 * (hMax - hMin));
  }
  return out;
};
export const wave = (y: number, amp: number, period: number, width = 600, th = 2) => {
  // A band th thick following a sine-like curve, as a filled shape (so one colour, no stroke).
  let top = `M0 ${y}`, bottom = '';
  for (let x = 0; x < width; x += period) top += `q${period / 4} ${-amp} ${period / 2} 0t${period / 2} 0`;
  bottom = `v${th}`;
  for (let x = width; x > 0; x -= period) bottom += `q${-period / 4} ${-amp} ${-period / 2} 0t${-period / 2} 0`;
  return `${top}${bottom}z`;
};
export const ground = (y: number) => R(0, y, 600, 60 - y);
/** Gabled wooden house (Oulu, Pikisaari; also lakeus barns). */
export const house = (x: number, base: number, w: number, h: number) => `M${x} ${base}v${-h}l${w / 2} ${-w * 0.42}l${w / 2} ${w * 0.42}v${h}z`;
/** Rounded hills (fells, granite shore rocks). */
export const hill = (x: number, base: number, w: number, h: number) => `M${x} ${base}c${w * 0.2} ${-h * 1.3} ${w * 0.8} ${-h * 1.3} ${w} 0z`;


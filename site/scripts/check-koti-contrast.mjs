// WCAG 2.2 AA check of every koti palette (src/lib/koti.ts), light and dark: text 4.5:1, the zip
// and rules 3:1 (non-text, 1.4.11). Exits 1 on any failure. `npm run check:koti`.
import { koti, KOTI_IDS, contrast } from '../src/lib/koti.ts';
const TEXT = 4.5, UI = 3;
const pairs = [
  ['onPrimary', 'primary', TEXT, 'text in the page header'],
  ['text', 'bg', TEXT], ['text', 'surface', TEXT], ['text', 'surface2', TEXT], ['text', 'tint', TEXT],
  ['muted', 'bg', TEXT], ['muted', 'surface', TEXT], ['muted', 'surface2', TEXT], ['muted', 'tint', TEXT],
  ['link', 'bg', TEXT], ['link', 'surface', TEXT], ['link', 'surface2', TEXT], ['link', 'tint', TEXT],
  ['jaa', 'bg', TEXT], ['ei', 'bg', TEXT], ['jaa', 'surface', TEXT], ['ei', 'surface', TEXT], ['jaa', 'tint', TEXT], ['ei', 'tint', TEXT],
  ['rule', 'bg', UI], ['accent', 'primary', UI, 'zip against the field'],
];
let bad = 0, n = 0;
for (const id of KOTI_IDS) {
  const k = koti(id);
  for (const mode of ['light', 'dark']) {
    for (const [a, b, min] of pairs) {
      n++;
      const r = contrast(k[mode][a], k[mode][b]);
      if (r < min) { bad++; console.log(`${id} ${mode}: ${a} ${k[mode][a]} on ${b} ${k[mode][b]} = ${r.toFixed(2)} < ${min}`); }
    }
  }
}
console.log(`${KOTI_IDS.length} palettes, ${n} pairs, ${bad} below AA`);
process.exit(bad ? 1 : 0);

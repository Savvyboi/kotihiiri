// Prints the main heraldic colour (tincture) of each municipality's coat of arms, for the koti
// theme's generator (src/lib/koti.ts, KOTI_PLACES). Finnish arms have one colour and one metal;
// this counts the fills of each colour family in the arms SVG and names the commonest colour
// (punainen/sininen/vihreä/musta), or the metal when no colour is used. Run it after new arms
// arrive and copy the result into KOTI_PLACES; review by eye, since shading can fool it.
//   node scripts/koti-tinctures.mjs
import fs from 'node:fs';
import path from 'node:path';
const dir = path.join(import.meta.dirname, '../public/images/cities');
const hex = (h) => { h = h.replace('#', ''); if (h.length === 3) h = [...h].map((c) => c + c).join(''); return [0, 2, 4].map((i) => parseInt(h.slice(i, i + 2), 16) / 255); };
function family([r, g, b]) {
  const max = Math.max(r, g, b), min = Math.min(r, g, b), l = (max + min) / 2, s = max === min ? 0 : (max - min) / (1 - Math.abs(2 * l - 1));
  if (s < 0.25) return l < 0.15 ? 'musta' : null; // greys are shading or silver
  let h = max === r ? ((g - b) / (max - min)) % 6 : max === g ? (b - r) / (max - min) + 2 : (r - g) / (max - min) + 4;
  h = (h * 60 + 360) % 360;
  if (h < 20 || h >= 330) return 'punainen';
  if (h < 65) return l > 0.35 ? 'kulta' : null; // gold; dark browns are shading
  if (h < 170) return 'vihrea';
  if (h < 260) return 'sininen';
  return 'punainen';
}
const out = {};
for (const f of fs.readdirSync(dir).filter((f) => f.endsWith('-arms.svg')).sort()) {
  const svg = fs.readFileSync(path.join(dir, f), 'utf8');
  const n = {};
  for (const m of svg.matchAll(/fill(?:=|:)\s*"?\s*(#[0-9a-fA-F]{6}\b|#[0-9a-fA-F]{3}\b)/g)) {
    const fam = family(hex(m[1])); if (fam) n[fam] = (n[fam] ?? 0) + 1;
  }
  const colour = ['punainen', 'sininen', 'vihrea'].filter((k) => n[k]).sort((a, b) => n[b] - n[a])[0];
  out[f.replace('-arms.svg', '')] = colour ?? (n.musta ? 'musta' : 'kulta');
}
console.log(JSON.stringify(out, null, 1));

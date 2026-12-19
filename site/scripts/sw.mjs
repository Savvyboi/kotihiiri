// Fills in dist/sw.js after `astro build` (public/sw.js is the source):
// - PRECACHE: the files the offline page (/ei-yhteytta/) needs, its stylesheets, fonts, scripts and
//   icons, as paths relative to the site root, read from the built page;
// - VERSION: a hash of the worker and the offline page, so a build that changes either one makes
//   browsers install the new worker and drop the old offline copy, and an unchanged build writes a
//   byte-identical sw.js (PLAN.md §2.2).
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import { fileURLToPath } from 'node:url';

const SITE = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const DIST = path.join(SITE, 'dist');
const base = (process.env.BASE_PATH || '/').replace(/\/?$/, '/');

const worker = path.join(DIST, 'sw.js');
const offline = fs.readFileSync(path.join(DIST, 'ei-yhteytta', 'index.html'), 'utf8');
const src = fs.readFileSync(worker, 'utf8');

const files = new Set();
for (const [, ref] of offline.matchAll(/\b(?:href|src)="([^"#?]+)(?:#[^"]*)?"/g)) {
  if (!ref.startsWith(base) || !/\.(?:css|js|woff2|svg|png|ico)$/.test(ref)) continue;
  const rel = ref.slice(base.length);
  if (fs.existsSync(path.join(DIST, rel))) files.add(rel);
}
const precache = [...files].sort();

const version = crypto.createHash('sha256')
  .update(src).update('\0').update(offline).update('\0').update(precache.join('\n'))
  .digest('hex').slice(0, 12);

const out = src
  .replace(/^const VERSION = 'dev';$/m, `const VERSION = '${version}';`)
  .replace(/^const PRECACHE = \[\];$/m, `const PRECACHE = ${JSON.stringify(precache)};`);
if (out === src) throw new Error('sw.mjs: VERSION/PRECACHE placeholders not found in dist/sw.js');
fs.writeFileSync(worker, out);
console.log(`sw.js: version ${version}, ${precache.length} files precached`);

// Writes the XML sitemaps into dist/ after `astro build`: one sitemap per municipality (split at
// 40,000 URLs; the protocol allows 50,000), one for the national pages, and sitemap-index.xml that
// robots.txt names. URLs come from the pages actually built, so nothing is listed that 404s.
// Every URL is on the canonical site (https://{site_domain}/), whichever host the build is for.
// No <lastmod>: the data has no reliable modification date per page, and a guessed one is worse
// than none. Output is sorted, so an unchanged site writes byte-identical files (PLAN.md §2.2).
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import YAML from 'yaml';

const SITE = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const ROOT = path.resolve(SITE, '..');
const DIST = path.join(SITE, 'dist');
const MAX = 40_000;

const project = YAML.parse(fs.readFileSync(path.join(ROOT, 'config/project.yaml'), 'utf8'));
const origin = (process.env.CANONICAL_URL?.trim() || `https://${String(project.site_domain).trim()}`)
  .replace(/^(?!https?:\/\/)/, 'https://').replace(/\/+$/, '');
const municipalities = new Set(Object.keys(YAML.parse(
  fs.readFileSync(path.join(ROOT, 'config/municipalities.yaml'), 'utf8')).municipalities));

// Kept out: the search and offline pages (noindex) and the folders that hold no pages.
const SKIP_DIRS = new Set(['_astro', 'pagefind', 'images', 'i18n', '.well-known']);
const NOINDEX = /^(?:(?:(?:sv|en)\/)?haku|ei-yhteytta)\/$/;

// Matters about one private person carry robots "noindex, nofollow" (src/lib/privacy.ts) and are
// left out. Only the head is read: the tag is in the first few kilobytes.
const HEAD = Buffer.alloc(16384);
function sensitive(rel) {
  const fd = fs.openSync(path.join(DIST, rel, 'index.html'), 'r');
  try {
    const n = fs.readSync(fd, HEAD, 0, HEAD.length, 0);
    return HEAD.toString('utf8', 0, n).includes('<meta name="robots" content="noindex, nofollow"');
  } finally { fs.closeSync(fd); }
}

/** Site paths ("helsinki/kaupunginvaltuusto/") of every built index.html, unsorted. */
function pages() {
  const out = [];
  const walk = (dir, rel) => {
    for (const e of fs.readdirSync(dir, { withFileTypes: true })) {
      if (e.isDirectory()) {
        if (rel === '' && SKIP_DIRS.has(e.name)) continue;
        walk(path.join(dir, e.name), `${rel}${e.name}/`);
      } else if (e.name === 'index.html') out.push(rel);
    }
  };
  walk(DIST, '');
  return out.filter((p) => !NOINDEX.test(p) && !sensitive(p));
}

const esc = (s) => s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
const url = (p) => esc(`${origin}/${p.split('/').map(encodeURIComponent).join('/')}`);

// Group by municipality (locale prefix ignored); everything else is "pages".
const groups = new Map();
for (const p of pages()) {
  const first = p.replace(/^(?:sv|en)\//, '').split('/')[0];
  const key = municipalities.has(first) ? first : 'pages';
  if (!groups.has(key)) groups.set(key, []);
  groups.get(key).push(p);
}

for (const f of fs.readdirSync(DIST)) if (/^sitemap.*\.xml$/.test(f)) fs.rmSync(path.join(DIST, f));
const files = [];
for (const key of [...groups.keys()].sort()) {
  const list = groups.get(key).sort();
  for (let i = 0; i * MAX < list.length; i += 1) {
    const name = `sitemap-${key}${i ? `-${i + 1}` : ''}.xml`;
    const body = list.slice(i * MAX, (i + 1) * MAX).map((p) => `<url><loc>${url(p)}</loc></url>`).join('\n');
    fs.writeFileSync(path.join(DIST, name),
      `<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n${body}\n</urlset>\n`);
    files.push(name);
  }
}
const index = `<?xml version="1.0" encoding="UTF-8"?>\n<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n${
  files.map((f) => `<sitemap><loc>${esc(`${origin}/${f}`)}</loc></sitemap>`).join('\n')}\n</sitemapindex>\n`;
fs.writeFileSync(path.join(DIST, 'sitemap-index.xml'), index);
// The same index at /sitemap.xml, the address crawlers and people try first: the bucket cannot
// redirect, and without it that address showed R2's own "Object not found" page.
fs.writeFileSync(path.join(DIST, 'sitemap.xml'), index);
const total = [...groups.values()].reduce((n, l) => n + l.length, 0);
console.log(`sitemaps: ${total} URLs in ${files.length} files, index ${origin}/sitemap-index.xml`);

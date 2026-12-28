// Where the site and the repository are on disk, for modules that read config/ and data/ at build
// time. Not from import.meta.url alone: Astro runs the prerender code from bundled chunks whose depth
// under dist/ changes between versions (dist/chunks/ in Astro 5, dist/.prerender/chunks/ in 7), so
// a fixed number of `..` pointed at the wrong folder. Walk up to the folder holding astro.config.mjs.
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

function findSite(): string {
  for (const start of [path.dirname(fileURLToPath(import.meta.url)), process.cwd()]) {
    let dir = start;
    for (;;) {
      if (fs.existsSync(path.join(dir, 'astro.config.mjs'))) return dir;
      const up = path.dirname(dir);
      if (up === dir) break;
      dir = up;
    }
  }
  throw new Error('site folder (with astro.config.mjs) not found');
}

/** The site/ folder. */
export const SITE_DIR = findSite();
/** The repository root (config/, data/). */
export const REPO_ROOT = path.dirname(SITE_DIR);

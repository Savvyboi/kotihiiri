// Kotihiiri service worker: makes the site installable and readable without a connection.
// The site has tens of thousands of pages, so nothing but the offline page is fetched ahead of
// time; pages and images are kept as the reader visits them, and the oldest are dropped past a
// limit. scripts/sw.mjs fills VERSION and PRECACHE after `astro build`; a new build with a
// different offline page or a changed worker gives a new VERSION, and the old caches are deleted.
const VERSION = 'dev';
const PRECACHE = [];

// Every URL is relative to the worker's scope, so the same file works under any base path.
const SCOPE = new URL(self.registration.scope);
const OFFLINE = new URL('ei-yhteytta/', SCOPE).href;
const CACHES = {
  shell: `kotihiiri-shell-${VERSION}`, // the offline page and what it needs
  static: 'kotihiiri-static',          // content-hashed files: /_astro/, Pagefind chunks
  pages: 'kotihiiri-pages',            // pages the reader opened
  images: 'kotihiiri-images',          // photos, coats of arms, icons
  assets: 'kotihiiri-assets',          // scripts and stylesheets with fixed names (enhance.js, koti/*.css)
};
const LIMITS = { static: 400, pages: 80, images: 150, assets: 60 };

self.addEventListener('install', (event) => {
  event.waitUntil((async () => {
    const cache = await caches.open(CACHES.shell);
    await cache.addAll([OFFLINE, ...PRECACHE.map((p) => new URL(p, SCOPE).href)]);
    await self.skipWaiting();
  })());
});

self.addEventListener('activate', (event) => {
  event.waitUntil((async () => {
    const keep = new Set(Object.values(CACHES));
    for (const key of await caches.keys()) {
      if (key.startsWith('kotihiiri-') && !keep.has(key)) await caches.delete(key);
    }
    if (self.registration.navigationPreload) await self.registration.navigationPreload.enable();
    await self.clients.claim();
  })());
});

/** Drops the oldest entries (Cache keeps insertion order) until at most `max` remain. */
async function trim(name, max) {
  const cache = await caches.open(name);
  const keys = await cache.keys();
  for (let i = 0; i < keys.length - max; i++) await cache.delete(keys[i]);
}

async function put(name, request, response) {
  const cache = await caches.open(name);
  await cache.delete(request); // so a re-visited page moves to the end and is dropped last
  await cache.put(request, response);
  const max = LIMITS[name.replace('kotihiiri-', '')];
  if (max) await trim(name, max);
}

/** Pages: always the network first, so a reader online never sees an old page. */
async function page(event) {
  const { request } = event;
  try {
    const response = (await event.preloadResponse) || (await fetch(request));
    if (response.ok && response.type === 'basic') event.waitUntil(put(CACHES.pages, request, response.clone()));
    return response;
  } catch (err) {
    const cached = await caches.match(request, { ignoreVary: true });
    if (cached) return cached;
    return (await caches.match(OFFLINE)) || Response.error();
  }
}

/** Scripts and stylesheets with fixed names: the network first, the cached copy offline. */
async function asset(event) {
  try {
    const response = await fetch(event.request);
    if (response.ok) event.waitUntil(put(CACHES.assets, event.request, response.clone()));
    return response;
  } catch (err) {
    return (await caches.match(event.request)) || Response.error();
  }
}

/** Files that never change under their name: the cache first. */
async function hashed(event) {
  const cached = await caches.match(event.request);
  if (cached) return cached;
  const response = await fetch(event.request);
  if (response.ok) event.waitUntil(put(CACHES.static, event.request, response.clone()));
  return response;
}

/** Images: the cached copy at once, refreshed in the background. */
async function image(event) {
  const cached = await caches.match(event.request);
  const fresh = fetch(event.request).then((response) => {
    if (response.ok) event.waitUntil(put(CACHES.images, event.request, response.clone()));
    return response;
  });
  if (cached) { event.waitUntil(fresh.catch(() => {})); return cached; }
  return fresh;
}

const HASHED = /^(?:_astro\/|pagefind\/(?:fragment|index|filter)\/|pagefind\/[^/]+\.pf_meta$)/;
const IMAGES = /^(?:images\/|favicon|apple-touch-icon\.png$|icon-[^/]+\.png$|logo-512\.png$|og\.png$|nav-icons\.svg$)/;

self.addEventListener('fetch', (event) => {
  const { request } = event;
  if (request.method !== 'GET') return;
  const url = new URL(request.url);
  if (url.origin !== SCOPE.origin || !url.pathname.startsWith(SCOPE.pathname)) return;
  const rest = url.pathname.slice(SCOPE.pathname.length);
  if (request.mode === 'navigate') event.respondWith(page(event));
  else if (HASHED.test(rest)) event.respondWith(hashed(event));
  else if (IMAGES.test(rest)) event.respondWith(image(event));
  else if (request.destination === 'script' || request.destination === 'style') event.respondWith(asset(event));
  // Everything else (JSON, CSV, feeds, downloads) goes to the network as if there were no worker.
});

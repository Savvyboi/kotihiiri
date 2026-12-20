// /nav-icons.svg: the menu's line icons (lib/navIcons.ts) as one sprite, fetched once and cached,
// so each page references an icon with a short <use> instead of carrying its path.
import type { APIRoute } from 'astro';
import { NAV_ICONS } from '../lib/navIcons';

export const GET: APIRoute = () => {
  const symbols = Object.entries(NAV_ICONS)
    .map(([id, d]) => `<symbol id="${id}" viewBox="0 0 20 20"><path d="${d}"/></symbol>`).join('');
  return new Response(`<svg xmlns="http://www.w3.org/2000/svg">${symbols}</svg>\n`, { headers: { 'Content-Type': 'image/svg+xml' } });
};

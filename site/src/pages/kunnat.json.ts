// /kunnat.json: the followed municipalities for the "Oma kunta" picker in the header (public/nav.js):
// id, name in the three site languages and whether a coat of arms is on the site. Fetched only when
// the picker opens, so pages do not carry the list.
import type { APIRoute } from 'astro';
import { cities, cityName } from '../lib/data';
import { cityImages } from '../lib/images';

export const GET: APIRoute = () => {
  const rows = cities().filter((c) => c.enabled).map((c) => ({
    i: c.id, fi: c.name_fi, sv: cityName(c, 'sv'), a: cityImages(c.id).arms ? 1 : 0,
  })).sort((a, b) => a.fi.localeCompare(b.fi, 'fi'));
  return new Response(JSON.stringify(rows), { headers: { 'Content-Type': 'application/json' } });
};

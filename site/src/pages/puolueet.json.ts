// /puolueet.json: data for the parties page's interactive parts (puolueet.astro), loaded when used:
// the agreement matrix of each municipality (pairs: city → "a|b" → [votes both took a side, same
// side]) and every vote where two or more parties took a side, for the two-party comparator.
import type { APIRoute } from 'astro';
import { partyView } from '../lib/national';

export const GET: APIRoute = () => {
  const v = partyView();
  const pairs = Object.fromEntries([...v.cityPairs].sort((a, b) => a[0].localeCompare(b[0]))
    .map(([c, m]) => [c, Object.fromEntries([...m].sort((a, b) => a[0].localeCompare(b[0])).map(([k, p]) => [k, [p.both, p.same]]))]));
  return new Response(JSON.stringify({ pairs, votes: v.compare }), { headers: { 'Content-Type': 'application/json' } });
};

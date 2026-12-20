// Party pairs and compared votes of the wellbeing services counties, for /alueet/puolueet/ (PLAN.md §23.6).
import type { APIRoute } from 'astro';
import { partyView } from '../../lib/national';

export const GET: APIRoute = () => {
  const v = partyView('region');
  const pairs = Object.fromEntries([...v.cityPairs].sort((a, b) => a[0].localeCompare(b[0]))
    .map(([c, m]) => [c, Object.fromEntries([...m].sort((a, b) => a[0].localeCompare(b[0])).map(([k, p]) => [k, [p.both, p.same]]))]));
  return new Response(JSON.stringify({ pairs, votes: v.compare }), { headers: { 'Content-Type': 'application/json' } });
};

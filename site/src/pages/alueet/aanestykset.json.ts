// Every vote of the wellbeing services counties, for /alueet/aanestykset/ (PLAN.md §23.6).
import type { APIRoute } from 'astro';
import { flaggedVotesRows } from '../../lib/voteFlags';

export const GET: APIRoute = () =>
  new Response(JSON.stringify(flaggedVotesRows('region')), { headers: { 'Content-Type': 'application/json' } });

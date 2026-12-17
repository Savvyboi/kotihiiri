// Every vote of every enabled municipality, for the votes page (/aanestykset/) and as a download.
import type { APIRoute } from 'astro';
import { flaggedVotesRows } from '../lib/voteFlags';

export const GET: APIRoute = () =>
  new Response(JSON.stringify(flaggedVotesRows()), { headers: { 'Content-Type': 'application/json' } });

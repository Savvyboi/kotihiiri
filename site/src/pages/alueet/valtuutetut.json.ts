// Every regional councillor, for /alueet/valtuutetut/ (PLAN.md §23.6).
import type { APIRoute } from 'astro';
import { councillorRows } from '../../lib/councillors';

export const GET: APIRoute = () =>
  new Response(JSON.stringify(councillorRows('region')), { headers: { 'Content-Type': 'application/json' } });

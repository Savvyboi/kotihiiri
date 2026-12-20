// Every meeting of the wellbeing services counties, for /alueet/kokoukset/ (PLAN.md §23.6).
import type { APIRoute } from 'astro';
import { allMeetingRows } from '../../lib/national';

export const GET: APIRoute = () =>
  new Response(JSON.stringify(allMeetingRows('region')), { headers: { 'Content-Type': 'application/json' } });

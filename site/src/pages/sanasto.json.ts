// /sanasto.json: the glossary (lib/glossary.ts) for the "?" explainers next to council terms
// (GlossaryTerm.astro, public/nav.js). Fetched when a reader first opens one, so pages carry only
// the term's id.
import type { APIRoute } from 'astro';
import { GLOSSARY } from '../lib/glossary';

export const GET: APIRoute = () =>
  new Response(JSON.stringify(Object.fromEntries(GLOSSARY.map((g) => [g.id, { term: g.term, text: g.text }]))),
    { headers: { 'Content-Type': 'application/json' } });

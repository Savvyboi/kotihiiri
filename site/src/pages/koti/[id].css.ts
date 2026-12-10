// /koti/<id>.css: one municipality's colours and drawings for the koti theme (src/lib/koti.ts).
// Fetched only by readers who pick the theme (Base.astro), so other readers download nothing.
import type { APIRoute, GetStaticPaths } from 'astro';
import { KOTI_IDS, kotiCss } from '../../lib/koti';

export const getStaticPaths: GetStaticPaths = () => KOTI_IDS.map((id) => ({ params: { id } }));

export const GET: APIRoute = ({ params }) =>
  new Response(kotiCss(params.id!), { headers: { 'Content-Type': 'text/css; charset=utf-8' } });

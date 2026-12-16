// /overworld/<slug>/<lang>.svg: a municipality's illustrated overworld map (src/lib/overworld/map.ts),
// one file per language because the place names on it are localized. Loaded lazily by
// OverworldMap.astro; self-contained, so it also works as a plain <img>.
import type { APIRoute, GetStaticPaths } from 'astro';
import { overworld, overworldSlugs, renderMap } from '../../../lib/overworld/map';
import { city, cityName } from '../../../lib/data';
import { t } from '../../../i18n';

const LANGS = ['fi', 'sv', 'en'] as const;

export const getStaticPaths: GetStaticPaths = () =>
  overworldSlugs().filter((s) => city(s)).flatMap((slug) => LANGS.map((lang) => ({ params: { slug, lang } })));

export const GET: APIRoute = ({ params }) => {
  const lang = params.lang as (typeof LANGS)[number];
  const c = city(params.slug!)!;
  const m = overworld(params.slug!)!;
  const title = t('ow.mapLabel', { city: cityName(c, lang) }, lang);
  return new Response(renderMap(m, lang, title), { headers: { 'Content-Type': 'image/svg+xml; charset=utf-8' } });
};

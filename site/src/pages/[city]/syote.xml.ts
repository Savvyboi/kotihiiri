// New agenda items in one municipality, as RSS (/{city}/syote.xml).
import type { APIRoute } from 'astro';
import { places, type City } from '../../lib/data';
import { cityEntries, rss } from '../../lib/feeds';
import { canonicalOrigin } from '../../lib/seo';

export function getStaticPaths() {
  return places().filter((c) => c.enabled).map((c) => ({ params: { city: c.id }, props: { city: c } }));
}

export const GET: APIRoute = ({ props }) => {
  const c = (props as { city: City }).city;
  return rss({
    site: canonicalOrigin(), self: `/${c.id}/syote.xml`, page: `/${c.id}/`,
    title: `Kotihiiri: ${c.name_fi}`,
    description: `${c.name_fi}: uusimmat asiat esityslistoilta ja pöytäkirjoista.`,
    entries: cityEntries(c.id),
  });
};

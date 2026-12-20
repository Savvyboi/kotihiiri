// The kunnat / alueet switch (PLAN.md §23.6). Listings that span places have two versions: the
// municipalities' at their usual address (/kokoukset/) and the wellbeing services counties' under
// /alueet/ (/alueet/kokoukset/, /sv/alueet/kokoukset/). Both are static pages, so the switch is a
// pair of plain links and works without JavaScript; public/nav.js remembers the reader's pick
// (localStorage `kotihiiri-taso`) and Base.astro's head script opens the remembered level, or the
// one a `?taso=alueet` / `?taso=kunnat` link asks for.
import { localeParams, type Locale } from '../i18n';
import type { PlaceKind } from './data';

export type Level = PlaceKind;
export const REGION_SEGMENT = 'alueet';

/** National pages that have a regions twin under /alueet/. */
export const LEVEL_PAGES = ['/', '/kokoukset/', '/aanestykset/', '/ilmoitustaulu/', '/kartta/', '/vertailu/', '/puolueet/', '/valtuutetut/', '/talous/'];

/** Static paths for a page with both levels: each locale × (municipalities, regions). The regions'
 * version sits under the locale's /alueet/ (the `[...lang]` rest parameter carries both parts). */
export function levelParams(): { params: { lang: string | undefined }; props: { locale: Locale; level: Level } }[] {
  return localeParams().flatMap(({ lang, locale }) => [
    { params: { lang }, props: { locale, level: 'municipality' as Level } },
    { params: { lang: lang ? `${lang}/${REGION_SEGMENT}` : REGION_SEGMENT }, props: { locale, level: 'region' as Level } },
  ]);
}

/** '/alueet/kokoukset/' → '/kokoukset/'; other paths unchanged. Takes a path without the locale. */
export function stripLevel(rest: string): string {
  return rest === `/${REGION_SEGMENT}/` ? '/' : rest.startsWith(`/${REGION_SEGMENT}/`) ? rest.slice(REGION_SEGMENT.length + 1) : rest;
}

/** The level a page belongs to, from its path without the locale. */
export function pathLevel(rest: string): Level {
  return rest === `/${REGION_SEGMENT}/` || rest.startsWith(`/${REGION_SEGMENT}/`) ? 'region' : 'municipality';
}

/** A national page's path at a level: levelPath('/kokoukset/', 'region') = '/alueet/kokoukset/'. */
export function levelPath(p: string, level: Level): string {
  const base = stripLevel(p);
  if (level === 'municipality') return base;
  return base === '/' ? `/${REGION_SEGMENT}/` : `/${REGION_SEGMENT}${base}`;
}

/** Whether a page (path without locale, either level) has a twin at the other level. */
export function hasTwin(rest: string): boolean {
  return LEVEL_PAGES.includes(stripLevel(rest.split(/[?#]/)[0]));
}

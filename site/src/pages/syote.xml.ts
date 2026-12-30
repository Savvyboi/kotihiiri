// New agenda items in every followed municipality, as RSS (/syote.xml).
import type { APIRoute } from 'astro';
import { FEED_SIZE, feedEntries, rss } from '../lib/feeds';
import { canonicalOrigin } from '../lib/seo';

export const GET: APIRoute = () => rss({
  site: canonicalOrigin(), self: '/syote.xml', page: '/kokoukset/',
  title: 'Kotihiiri: uusimmat asiat kaikista kunnista',
  description: 'Uusimmat esityslistojen ja pöytäkirjojen asiat kaikista Kotihiiren seuraamista kunnista.',
  entries: feedEntries().slice(0, FEED_SIZE),
});

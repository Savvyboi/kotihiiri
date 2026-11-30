// Search and answer-engine metadata: canonical URLs, Open Graph, schema.org JSON-LD.
// Every absolute URL points at the canonical site (https://{site_domain}/ from config/project.yaml),
// whichever host a build is for, so the GitHub Pages copy and previews never compete with it.
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import YAML from 'yaml';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../../..');

let origin: string | undefined;
/** https://kotihiiri.eu — no trailing slash. CANONICAL_URL overrides it (tests, a domain move). */
export function canonicalOrigin(): string {
  if (origin === undefined) {
    const env = process.env.CANONICAL_URL?.trim();
    if (env) origin = env.replace(/\/+$/, '');
    else {
      const raw = YAML.parse(fs.readFileSync(path.join(ROOT, 'config/project.yaml'), 'utf8'));
      const domain = String(raw?.site_domain ?? '').trim().replace(/^https?:\/\//, '').replace(/\/+$/, '');
      origin = domain ? `https://${domain}` : '';
    }
  }
  return origin;
}

/** Absolute canonical URL of a site path (a path without the build's base, e.g. "/helsinki/"). */
export function absUrl(p: string): string {
  return `${canonicalOrigin()}${p.startsWith('/') ? p : `/${p}`}`;
}

/** Strip the build's base path from a path made with localePath/assetPath. */
export function unbase(p: string): string {
  const b = import.meta.env.BASE_URL.replace(/\/$/, '');
  return b && p.startsWith(b) ? p.slice(b.length) || '/' : p;
}

export const OG_LOCALE: Record<string, string> = { fi: 'fi_FI', sv: 'sv_FI', en: 'en_GB' };

/** Stable @id of the site's publisher and of the site itself, referenced from every page's JSON-LD. */
export const ORG_ID = () => absUrl('/#organization');
export const SITE_ID = () => absUrl('/#website');

/** Plain text for a meta description: one line, at most `max` characters, cut at a word. */
export function metaText(s: string | undefined, max = 160): string | undefined {
  if (!s) return undefined;
  const one = s.replace(/\s+/g, ' ').trim();
  if (one.length <= max) return one;
  const cut = one.slice(0, max - 1);
  const sp = cut.lastIndexOf(' ');
  return `${(sp > max * 0.6 ? cut.slice(0, sp) : cut).replace(/[\s,;:.–-]+$/, '')}…`;
}

/** JSON for a <script type="application/ld+json">, safe inside HTML. */
export function ldJson(data: unknown): string {
  return JSON.stringify(data).replace(/</g, '\\u003c');
}

/** The municipality as a public body (its council, boards and committees are part of it). */
export function cityLd(c: { id: string; name_fi: string; name_sv?: string }) {
  return {
    '@type': 'GovernmentOrganization', '@id': absUrl(`/${c.id}/#kunta`), name: c.name_fi,
    ...(c.name_sv && c.name_sv !== c.name_fi ? { alternateName: c.name_sv } : {}),
    url: absUrl(`/${c.id}/`),
    areaServed: { '@type': 'AdministrativeArea', name: c.name_fi, containedInPlace: { '@type': 'Country', name: 'Finland' } },
  };
}

/** A council, board or committee of a municipality. */
export function bodyLd(c: { id: string; name_fi: string; name_sv?: string }, name: string, slug: string) {
  return { '@type': 'GovernmentOrganization', name, url: absUrl(`/${c.id}/${slug}/`), parentOrganization: cityLd(c) };
}

/** Reference to the site's publisher (defined in full on the home page). */
export const publisherRef = () => ({ '@type': 'Organization', '@id': ORG_ID(), name: 'Kotihiiri', url: absUrl('/') });

// Personal-data safeguards applied at build time (PLAN.md §2.2 rule 8, §24).
// - config/takedowns.yaml: listed items are left out of every page, and listed strings become
//   "[poistettu]" in everything read from data/ (meetings, speeches, briefs, initiatives), the
//   same rule `kunta export` applies to the downloads.
// - Sensitive kinds of matters (appeals, permits for one applicant, damages, recruitment,
//   confidential items) stay on the site but out of search engines, the sitemaps and site search.
// - The "report an error / removal request" link on item and meeting pages.
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import YAML from 'yaml';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../../..');
const REDACTED = '[poistettu]';

interface Takedowns { items: Set<string>; strings: string[] }
let takedowns: Takedowns | undefined;

/** config/takedowns.yaml. KUNTA_TAKEDOWNS points at another file (tests). */
export function loadTakedowns(): Takedowns {
  if (takedowns) return takedowns;
  const p = process.env.KUNTA_TAKEDOWNS ?? path.join(ROOT, 'config/takedowns.yaml');
  const raw = fs.existsSync(p) ? (YAML.parse(fs.readFileSync(p, 'utf8')) ?? {}) : {};
  takedowns = {
    items: new Set<string>((raw.items ?? []).map((x: unknown) => String(x).trim()).filter(Boolean)),
    strings: (raw.strings ?? []).map((x: unknown) => String(x)).filter((s: string) => s.trim().length > 0),
  };
  return takedowns;
}

export function redactTakedownStrings(text: string): string {
  let out = text;
  for (const s of loadTakedowns().strings) if (out.includes(s)) out = out.split(s).join(REDACTED);
  return out;
}

/** JSON.parse reviver that redacts the takedown strings in every string value, or undefined when
 * there are none (so the common case parses at full speed). `inner` runs first. */
export function takedownReviver(inner?: (key: string, value: unknown) => unknown) {
  if (!loadTakedowns().strings.length) return inner;
  return function (this: unknown, key: string, value: unknown) {
    const v = inner ? inner.call(this, key, value) : value;
    return typeof v === 'string' ? redactTakedownStrings(v) : v;
  };
}

/** JSON.parse with the takedown strings redacted. */
export function parseData<T>(text: string, inner?: (key: string, value: unknown) => unknown): T {
  return JSON.parse(text, takedownReviver(inner)) as T;
}

export function isTakenDown(itemId: string): boolean {
  return loadTakedowns().items.has(itemId);
}

// Matters about one private person or applicant. Their pages keep everything the minutes publish,
// but are noindex/nofollow, left out of the sitemaps and of site search, so a person's name in one
// of them is not one search away. Measured on 2026-12-23: about 2,200 of 29,500 items (7 %).
// Policy items that only mention these words (e.g. "lastensuojelun palveluverkko") do not match.
const SENSITIVE = new RegExp([
  'oikaisuvaatimu', 'rättelseyrkande', // appeals for rectification (fees, decisions on one person)
  'valitu(?:s|ks|st)', 'besvär', // appeals to a court
  'vahingonkorvau', 'skadestånd', // damages
  'lunastu', 'inlösen', // expropriation of one property
  'poikkeamis(?:lupa|hakemu|päätö)', 'undantagslov', 'rakennuslup', 'bygglov', 'maisematyölup', // one applicant's permits
  '(?:virka|työ)suhteeseen ottaminen', 'viran täyttäminen', 'virkaan valin', 'tjänst(?:en)? tillsätt',
  '(?:virka|työ)suhteen (?:irtisano|päättämi|purka)', 'kirjallinen varoitus', // staff matters
  'oppila(?:s|an|sta) (?:asia|erottami|koskeva)', 'toimeentulotu', 'huostaan', // individual pupils, clients
  'salassa ?pidettävä', 'sekretessbelagd', // withheld under the Publicity Act
].join('|'), 'i');

export function isSensitive(title: string | undefined): boolean {
  return !!title && SENSITIVE.test(title);
}

/** mailto: link for "Ilmoita virheestä / poistopyyntö", with the page and the record's id filled in. */
export function reportHref(contact: string, page: { url: string; id: string; title: string }): string {
  const subject = `Kotihiiri: virhe tai poistopyyntö – ${page.id}`;
  const body = [
    `Sivu: ${page.url}`,
    `Tunniste: ${page.id}`,
    `Otsikko: ${page.title}`,
    '',
    'Mikä tiedoissa on väärin tai mitä pyydät poistamaan, ja miksi?',
    '',
  ].join('\n');
  return `mailto:${contact}?subject=${encodeURIComponent(subject)}&body=${encodeURIComponent(body)}`;
}

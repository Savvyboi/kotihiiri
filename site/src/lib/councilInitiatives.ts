// Council initiatives (valtuustoaloitteet), written by `kunta council-initiatives` from the minutes
// to data/{city}/council_initiatives.json (PLAN.md §21): who made each one, how many others signed,
// the signers where an initiative document listed them, and every item that handled it.
import fs from 'node:fs';
import { parseData } from './privacy';
import path from 'node:path';
import { DATA_DIR } from './data';

export interface CouncilSigner { name: string; person_id: string }
export type CouncilEventKind = 'filed' | 'statement' | 'board' | 'board_answer' | 'answer';
export interface CouncilEvent { date: string; body_id: string; item_id: string; kind: CouncilEventKind; stage?: string }
export interface CouncilInitiative {
  id: string; title: string;
  authors?: CouncilSigner[]; groups?: string[]; author_text?: string;
  others?: number; signers?: CouncilSigner[]; signers_source?: string;
  filed?: string; first_seen: string; answered?: string;
  status: 'filed' | 'in_progress' | 'answered';
  events: CouncilEvent[];
  documents?: { title: string; url: string }[];
}

const cache = new Map<string, CouncilInitiative[]>();

/** A city's council initiatives, newest first (by the date filed, or first seen). */
export function councilInitiatives(cityId: string): CouncilInitiative[] {
  if (!cache.has(cityId)) {
    const p = path.join(DATA_DIR, cityId, 'council_initiatives.json');
    cache.set(cityId, fs.existsSync(p) ? parseData<{ initiatives: CouncilInitiative[] }>(fs.readFileSync(p, 'utf8')).initiatives : []);
  }
  return cache.get(cityId)!;
}

/** The anchor of one initiative on the city's list. */
export const initiativeAnchor = (x: CouncilInitiative) => `va-${x.id.split('/')[1]}`;
export const councilInitiativesUrl = (cityId: string) => `/${cityId}/valtuustoaloitteet/`;

/** How many councillors signed: the authors and the others the minutes count, or the signer list
 * read from the initiative, whichever is larger. Undefined when nothing says. */
export function signerCount(x: CouncilInitiative): number | undefined {
  const fromMinutes = x.others !== undefined ? x.others + Math.max(1, x.authors?.length ?? 0) : undefined;
  const listed = x.signers?.length;
  if (fromMinutes === undefined) return listed;
  return Math.max(fromMinutes, listed ?? 0);
}

const byItemCache = new Map<string, Map<string, CouncilInitiative>>();

/** item id → the initiative it handled. */
export function initiativeByItem(cityId: string): Map<string, CouncilInitiative> {
  if (!byItemCache.has(cityId)) {
    const m = new Map<string, CouncilInitiative>();
    for (const x of councilInitiatives(cityId)) for (const e of x.events) if (!m.has(e.item_id)) m.set(e.item_id, x);
    byItemCache.set(cityId, m);
  }
  return byItemCache.get(cityId)!;
}

export interface PersonInitiatives { made: CouncilInitiative[]; signed: CouncilInitiative[] }
const byPersonCache = new Map<string, Map<string, PersonInitiatives>>();

/** person id → the initiatives they made (named as an author) and the ones they only signed. */
export function initiativesByPerson(cityId: string): Map<string, PersonInitiatives> {
  if (!byPersonCache.has(cityId)) {
    const m = new Map<string, PersonInitiatives>();
    const get = (id: string) => { if (!m.has(id)) m.set(id, { made: [], signed: [] }); return m.get(id)!; };
    for (const x of councilInitiatives(cityId)) {
      const authors = new Set((x.authors ?? []).map((a) => a.person_id));
      for (const id of authors) get(id).made.push(x);
      for (const s of x.signers ?? []) if (!authors.has(s.person_id)) get(s.person_id).signed.push(x);
    }
    byPersonCache.set(cityId, m);
  }
  return byPersonCache.get(cityId)!;
}

/** item id → its page path, for links from the timeline (`city/body/date/n` → `/city/body/date/n/`). */
export const eventItemPath = (itemId: string) => `/${itemId}/`;

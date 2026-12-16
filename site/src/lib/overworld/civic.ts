// Connect overworld landmarks to the municipality's decisions (docs/overworld-architecture.md,
// "Civic links"). Computed at build time from the meetings the site already has, so the links are
// as fresh as the data: the town hall shows the latest council and board meetings; a library, a pool
// or a dining street shows agenda items whose title names it, or failing that, items on its topic
// (any library, any swimming hall).

import { bodies, meetingFiles, type AgendaItem, type Meeting } from '../data';
import type { OwCivicQuery } from './map';

export interface CivicHit { item?: AgendaItem; meeting: Meeting; title: string }
export interface CivicLinks { match: 'body' | 'name' | 'topic' | 'none'; count: number; hits: CivicHit[] }

const WINDOW_DAYS = 548; // about 18 months

const norm = (s: string) => s.toLocaleLowerCase('fi');

function itemsSince(city: string): { item: AgendaItem; meeting: Meeting }[] {
  const files = meetingFiles(city);
  if (!files.length) return [];
  // The window ends at the newest meeting, not today, so a rebuild of the same data is the same.
  const newest = files[0].meeting.date;
  const from = new Date(Date.parse(newest) - WINDOW_DAYS * 864e5).toISOString().slice(0, 10);
  const out: { item: AgendaItem; meeting: Meeting }[] = [];
  for (const f of files) {
    if (f.meeting.date < from) break;
    for (const item of f.items) out.push({ item, meeting: f.meeting });
  }
  return out;
}

const memo = new Map<string, { item: AgendaItem; meeting: Meeting }[]>();
function recent(city: string) {
  if (!memo.has(city)) memo.set(city, itemsSince(city));
  return memo.get(city)!;
}

function matchWords(words: string[]): (title: string) => boolean {
  const res = words.filter(Boolean).map((w) => new RegExp(`(^|[^\\p{L}])${w.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}`, 'iu'));
  return (title) => res.some((re) => re.test(title));
}

export function civicLinks(city: string, q: OwCivicQuery, max = 3): CivicLinks {
  if (q.bodyKinds.length) {
    const ids = new Set(bodies(city).filter((b) => q.bodyKinds.includes(b.kind)).map((b) => b.id));
    const meetings = meetingFiles(city).filter((f) => ids.has(f.meeting.body_id));
    return {
      match: meetings.length ? 'body' : 'none',
      count: meetings.length,
      hits: meetings.slice(0, max).map((f) => ({ meeting: f.meeting, title: '' })),
    };
  }
  const items = recent(city);
  for (const [match, words] of [['name', q.keywords], ['topic', q.topic ?? []]] as const) {
    if (!words.length) continue;
    const test = matchWords(words.map(norm));
    const hits = items.filter(({ item }) => test(norm(item.title)));
    if (hits.length) {
      // One hit per case: the same title often comes back at board and council.
      const seen = new Set<string>();
      const uniq = hits.filter(({ item }) => { const k = norm(item.title); if (seen.has(k)) return false; seen.add(k); return true; });
      return { match, count: uniq.length, hits: uniq.slice(0, max).map(({ item, meeting }) => ({ item, meeting, title: item.title })) };
    }
  }
  return { match: 'none', count: 0, hits: [] };
}

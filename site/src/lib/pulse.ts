// The home page's pulse: monthly counts for the sparklines and three short feeds (closest recent
// votes, votes where a group split, newest initiatives), computed at build time.
import { placesOf, meetingFiles, type PlaceKind } from './data';
import { flaggedVotesRows } from './voteFlags';
import { allInitiativeRows } from './initiatives';

export interface Monthly { months: string[]; meetings: number[]; items: number[]; votes: number[] }

/** The last `n` calendar months that have data, oldest first. */
export function monthly(n = 12, kind: PlaceKind = 'municipality'): Monthly {
  const m = new Map<string, [number, number, number]>();
  for (const c of placesOf(kind).filter((x) => x.enabled)) {
    for (const f of meetingFiles(c.id)) {
      const k = f.meeting.date.slice(0, 7);
      const v = m.get(k) ?? [0, 0, 0];
      v[0] += 1; v[1] += f.items.length; v[2] += f.items.reduce((s, i) => s + i.votes.length, 0);
      m.set(k, v);
    }
  }
  // The current month is still filling up: end with the last whole month so the line does not dip.
  const thisMonth = new Date().toISOString().slice(0, 7);
  const last = [...m.keys()].filter((k) => k < thisMonth).sort().at(-1) ?? [...m.keys()].sort().at(-1);
  if (!last) return { months: [], meetings: [], items: [], votes: [] };
  const months: string[] = [];
  let [y, mo] = last.split('-').map(Number);
  for (let i = 0; i < n; i++) { months.unshift(`${y}-${String(mo).padStart(2, '0')}`); mo -= 1; if (!mo) { mo = 12; y -= 1; } }
  const pick = (i: number) => months.map((k) => m.get(k)?.[i] ?? 0);
  return { months, meetings: pick(0), items: pick(1), votes: pick(2) };
}

export function pulse(kind: PlaceKind = 'municipality') {
  const rows = flaggedVotesRows(kind);
  const newest = rows.reduce((a, r) => (r.d > a ? r.d : a), '');
  const since = newest ? new Date(Date.parse(newest) - 120 * 864e5).toISOString().slice(0, 10) : '';
  const recent = rows.filter((r) => r.d >= since && r.j + r.e > 0);
  // One line per agenda item: an item with several votes (amendments, a motion to send it back) would
  // otherwise fill the list with the same title.
  const onePerItem = <T extends { u: string }>(list: T[]) => {
    const seen = new Set<string>();
    return list.filter((r) => !seen.has(r.u) && seen.add(r.u));
  };
  const closest = onePerItem([...recent].sort((a, b) => Math.abs(a.j - a.e) - Math.abs(b.j - b.e) || b.d.localeCompare(a.d))).slice(0, 5);
  const split = onePerItem(rows.filter((r) => r.sp).sort((a, b) => b.d.localeCompare(a.d))).slice(0, 5);
  // Residents' initiatives (kuntalaisaloite.fi) are municipal only.
  const initiatives = kind === 'municipality' ? allInitiativeRows().slice(0, 5) : [];
  return { closest, split, initiatives };
}

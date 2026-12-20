// Views across every enabled municipality: all meetings (/kokoukset/) and parties (/puolueet/).
import { allVotes, bodies, bodyName, placesOf, itemUrl, meetingFiles, meetingUrl, voteOutcome, type Choice, type VoteRow, type PlaceKind } from './data';
import { ballotGroup, councilRoster, findPerson, personGroup } from './people';
import { PARTY_ORDER, partyOf, type Party } from './parties';

/** One meeting as a row of the meetings page, short keys because every meeting is in one file. */
export interface MeetingRow {
  d: string; // date
  h: string; // start time, or ''
  c: string; // municipality id
  b: string; // body name
  k: string; // body kind
  s: 'agenda' | 'decisions' | 'minutes';
  n: number; // items
  v: number; // votes
  u: string; // meeting page path (Finnish)
}

const meetingCache = new Map<PlaceKind, MeetingRow[]>();

/** Every meeting of one level's places: municipalities (default) or regions (PLAN.md §23.6). */
export function allMeetingRows(kind: PlaceKind = 'municipality'): MeetingRow[] {
  const hit = meetingCache.get(kind);
  if (hit) return hit;
  const rows: MeetingRow[] = [];
  for (const c of placesOf(kind).filter((x) => x.enabled)) {
    const kinds = new Map(bodies(c.id).map((b) => [b.id, b.kind]));
    for (const { meeting, items } of meetingFiles(c.id)) {
      rows.push({
        d: meeting.date, h: meeting.start_time ?? '', c: c.id, b: bodyName(meeting.body_id),
        k: kinds.get(meeting.body_id) ?? 'other', s: meeting.stage, n: items.length,
        v: items.reduce((k, i) => k + i.votes.length, 0), u: meetingUrl(meeting),
      });
    }
  }
  const sorted = rows.sort((a, b) => b.d.localeCompare(a.d) || a.c.localeCompare(b.c) || a.u.localeCompare(b.u));
  meetingCache.set(kind, sorted);
  return sorted;
}

/** Parties named on councils; "other" groups and members without a group are left out. */
export const NAMED_PARTIES = PARTY_ORDER.filter((p) => p !== 'other' && p !== 'none');

export interface PartyStat {
  party: Party;
  seats: number; // council seats this term, summed over municipalities
  munis: number; // municipalities where the party holds a council seat
  positions: number; // votes where the party's members took a side (a Jaa or Ei majority)
  wins: number; // of those, votes the side won
  together: number; // members' ballots cast with the party's majority
  cast: number; // members' Jaa, Ei and blank ballots in those votes
}

export interface PartyView {
  stats: PartyStat[];
  /** For each pair of parties: votes where both took a side, and how often the same one. */
  pairs: Map<string, { both: number; same: number }>;
  votes: number; // votes with members' names and a known party
  munis: number; // municipalities those votes come from
  /** Per party: council seats per municipality, most seats first. */
  seats: Map<Party, { city: string; n: number; of: number }[]>;
  /** Per party: every vote where it took a side, newest first. */
  sides: Map<Party, PartySide[]>;
  /** The same pair counts within each municipality. */
  cityPairs: Map<string, Map<string, { both: number; same: number }>>;
  /** Per party: its members' motions (counter-proposals, sending back, tabling, riders) adopted or rejected. */
  motions: Map<Party, { adopted: number; rejected: number }>;
  /** Every vote where at least two parties took a side, for the two-party comparator. */
  compare: CompareRow[];
}

/** d date, c municipality, t title, u item page (Finnish), s each sided party's choice (j or e). */
export interface CompareRow { d: string; c: string; t: string; u: string; s: Partial<Record<Party, 'j' | 'e'>> }

export interface PartySide { row: VoteRow; city: string; choice: 'jaa' | 'ei'; won: boolean }

export const pairKey = (a: Party, b: Party) => `${a}|${b}`;

const partyCache = new Map<PlaceKind, PartyView>();

/** Seats from each council's roster; voting behaviour from every vote that names its voters. */
export function partyView(kind: PlaceKind = 'municipality'): PartyView {
  const hit = partyCache.get(kind);
  if (hit) return hit;
  const stats = new Map<Party, PartyStat>(NAMED_PARTIES.map((p) => [p, {
    party: p, seats: 0, munis: 0, positions: 0, wins: 0, together: 0, cast: 0,
  }]));
  const pairs = new Map<string, { both: number; same: number }>();
  const seats = new Map<Party, { city: string; n: number; of: number }[]>(NAMED_PARTIES.map((p) => [p, []]));
  const sides = new Map<Party, PartySide[]>(NAMED_PARTIES.map((p) => [p, []]));
  const cityPairs = new Map<string, Map<string, { both: number; same: number }>>();
  const motions = new Map<Party, { adopted: number; rejected: number }>(NAMED_PARTIES.map((p) => [p, { adopted: 0, rejected: 0 }]));
  const compare: CompareRow[] = [];
  let votes = 0;
  const voteMunis = new Set<string>();
  for (const c of placesOf(kind).filter((x) => x.enabled)) {
    const roster = councilRoster(c.id);
    const here = new Map<Party, number>();
    const total = (roster?.seats ?? []).reduce((k, s) => k + s.n, 0);
    for (const s of roster?.seats ?? []) {
      const st = stats.get(s.party);
      if (!st) continue;
      st.seats += s.n;
      here.set(s.party, (here.get(s.party) ?? 0) + s.n);
    }
    for (const [p, n] of here) {
      stats.get(p)!.munis += 1;
      seats.get(p)!.push({ city: c.id, n, of: total });
    }
    const local = new Map<string, { both: number; same: number }>();
    for (const { items } of meetingFiles(c.id)) {
      for (const it of items) {
        for (const m of it.motions ?? []) {
          if (m.outcome !== 'adopted' && m.outcome !== 'rejected') continue;
          const p = findPerson(c.id, m.proposer_ref.raw);
          const party = partyOf(p ? personGroup(p) : undefined);
          const st = party && motions.get(party);
          if (st) st[m.outcome] += 1;
        }
      }
    }
    for (const row of allVotes(c.id)) {
      const outcome = voteOutcome(row.vote);
      const tally = new Map<Party, Record<Choice, number>>();
      for (const b of row.vote.ballots) {
        const party = partyOf(ballotGroup(c.id, b));
        if (!party || !stats.has(party)) continue;
        const t = tally.get(party) ?? { jaa: 0, ei: 0, tyhja: 0, poissa: 0 };
        t[b.choice] += 1;
        tally.set(party, t);
      }
      if (!tally.size) continue;
      votes += 1;
      voteMunis.add(c.id);
      const side = new Map<Party, 'jaa' | 'ei'>();
      for (const [party, t] of tally) {
        if (t.jaa === t.ei) continue; // split evenly, or no Jaa or Ei at all
        const choice = t.jaa > t.ei ? 'jaa' : 'ei';
        const st = stats.get(party)!;
        side.set(party, choice);
        st.positions += 1;
        if (choice === outcome) st.wins += 1;
        sides.get(party)!.push({ row, city: c.id, choice, won: choice === outcome });
        st.together += t[choice];
        st.cast += t.jaa + t.ei + t.tyhja;
      }
      const sided = NAMED_PARTIES.filter((p) => side.has(p));
      for (let i = 0; i < sided.length; i++) {
        for (let j = i + 1; j < sided.length; j++) {
          const k = pairKey(sided[i], sided[j]);
          const same = side.get(sided[i]) === side.get(sided[j]);
          for (const map of [pairs, local]) {
            const pr = map.get(k) ?? { both: 0, same: 0 };
            pr.both += 1;
            if (same) pr.same += 1;
            map.set(k, pr);
          }
        }
      }
      if (sided.length >= 2) {
        compare.push({ d: row.meeting.date, c: c.id, t: row.item.title.length > 160 ? `${row.item.title.slice(0, 159).trimEnd()}…` : row.item.title,
          u: itemUrl(row.item), s: Object.fromEntries(sided.map((p) => [p, side.get(p) === 'jaa' ? 'j' : 'e'])) });
      }
    }
    if (local.size) cityPairs.set(c.id, local);
  }
  for (const list of seats.values()) list.sort((a, b) => b.n - a.n || a.city.localeCompare(b.city));
  for (const list of sides.values()) {
    list.sort((a, b) => b.row.meeting.date.localeCompare(a.row.meeting.date) || a.row.item.id.localeCompare(b.row.item.id));
  }
  compare.sort((a, b) => b.d.localeCompare(a.d) || a.c.localeCompare(b.c) || a.u.localeCompare(b.u, 'fi', { numeric: true }));
  const view = { stats: [...stats.values()], pairs, votes, munis: voteMunis.size, seats, sides, cityPairs, motions, compare };
  partyCache.set(kind, view);
  return view;
}

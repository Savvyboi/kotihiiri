// Derived figures for a person's page (PLAN.md §13 /{city}/henkilot/{person}/), all computed from
// data the site already has: how often the person votes with each council group and with
// councillors of other groups, who they make and sign council initiatives with, and the words that
// set their speeches apart from everyone else's. Nothing here reads a new source.
import { allVotes, councilBody, speeches, type Choice, type VoteRow } from './data';
import { ballotGroup, findPerson, groupMajorities, personGroup, speaker } from './people';
import { initiativesByPerson } from './councilInitiatives';
import { partyOf, PARTY_ORDER, type Party } from './parties';
import type { Person } from './data';

type Cast = Exclude<Choice, 'poissa'>;
interface ResolvedBallot { id: string; choice: Choice; group?: string }

const resolved = new WeakMap<VoteRow, ResolvedBallot[]>();
/** A vote's ballots with each voter resolved to a person id (unresolved names dropped). */
function ballotsOf(cityId: string, row: VoteRow): ResolvedBallot[] {
  let out = resolved.get(row);
  if (!out) {
    out = [];
    for (const b of row.vote.ballots) {
      const p = findPerson(cityId, b.person_ref.raw);
      if (p) out.push({ id: p.id, choice: b.choice, group: ballotGroup(cityId, b) });
    }
    resolved.set(row, out);
  }
  return out;
}

const majorities = new WeakMap<VoteRow, ReturnType<typeof groupMajorities>>();
const majorityOf = (row: VoteRow) => {
  let m = majorities.get(row);
  if (!m) majorities.set(row, m = groupMajorities(row));
  return m;
};

const cast = (c: Choice): c is Cast => c !== 'poissa';
const NO_GROUP = /^(ei valtuustoryhm|ingen grupp)/i;

/** Lower bound of the 95 % Wilson interval: ranks 31/32 above 10/10. */
function wilson(same: number, total: number): number {
  const z = 1.96;
  const p = same / total;
  return (p + (z * z) / (2 * total) - z * Math.sqrt((p * (1 - p) + (z * z) / (4 * total)) / total)) / (1 + (z * z) / total);
}

export interface GroupAgreement { group: string; party: Party; same: number; total: number; own: boolean }
export interface Ally { person: Person; group?: string; same: number; total: number }
export interface VoteCloseness { groups: GroupAgreement[]; allies: Ally[]; votes: number }

/** The fewest shared votes before a share is shown: below this one meeting can swing it. */
export const MIN_SHARED = 10;

/**
 * How often the person's ballot matched each group's majority, and the councillors of other
 * groups who voted the same way most often. Council votes only, so every share compares the same
 * kind of decision; a vote counts when both sides cast jaa, ei or tyhjä.
 */
export function voteCloseness(person: Person): VoteCloseness {
  const cityId = person.city;
  const councilId = councilBody(cityId)?.id;
  const own = personGroup(person);
  const groups = new Map<string, GroupAgreement>();
  const pairs = new Map<string, { same: number; total: number; group?: string }>();
  let votes = 0;
  for (const row of allVotes(cityId)) {
    if (row.meeting.body_id !== councilId) continue;
    const ballots = ballotsOf(cityId, row);
    const mine = ballots.find((b) => b.id === person.id);
    if (!mine || !cast(mine.choice)) continue;
    votes += 1;
    for (const g of majorityOf(row)) {
      if (g.choice === 'split' || g.choice === 'poissa' || NO_GROUP.test(g.group)) continue;
      const a = groups.get(g.group) ?? { group: g.group, party: g.party, same: 0, total: 0, own: g.group === (mine.group ?? own) };
      a.total += 1;
      if (g.choice === mine.choice) a.same += 1;
      groups.set(g.group, a);
    }
    for (const b of ballots) {
      if (b.id === person.id || !cast(b.choice)) continue;
      const p = pairs.get(b.id) ?? { same: 0, total: 0 };
      p.total += 1;
      if (b.choice === mine.choice) p.same += 1;
      p.group = p.group ?? b.group;
      pairs.set(b.id, p);
    }
  }
  const people = new Map<string, Person>();
  for (const row of allVotes(cityId)) {
    if (row.meeting.body_id !== councilId) continue;
    for (const b of row.vote.ballots) {
      const p = findPerson(cityId, b.person_ref.raw);
      if (p && pairs.has(p.id)) people.set(p.id, p);
    }
    if (people.size === pairs.size) break;
  }
  const ownParty = partyOf(own);
  const allies = [...pairs].flatMap(([id, s]) => {
    const p = people.get(id);
    if (!p || s.total < MIN_SHARED) return [];
    const group = s.group && !NO_GROUP.test(s.group) ? s.group : personGroup(p);
    // other groups only: a councillor's own group agrees with them by design
    if (group && own && (group === own || (ownParty && partyOf(group) === ownParty))) return [];
    return [{ person: p, group, same: s.same, total: s.total }];
  }).sort((a, b) => wilson(b.same, b.total) - wilson(a.same, a.total) || b.total - a.total || a.person.name.localeCompare(b.person.name, 'fi'))
    .slice(0, 5);
  return {
    votes,
    allies,
    groups: [...groups.values()].filter((g) => g.total >= MIN_SHARED)
      .sort((a, b) => Number(b.own) - Number(a.own) || b.same / b.total - a.same / a.total
        || PARTY_ORDER.indexOf(a.party) - PARTY_ORDER.indexOf(b.party)),
  };
}

export interface Partner { id: string; name: string; n: number }

/** Councillors who made or signed the same council initiatives as the person, most shared first. */
export function initiativePartners(person: Person, limit = 8): Partner[] {
  const ci = initiativesByPerson(person.city).get(person.id);
  if (!ci) return [];
  const counts = new Map<string, Partner>();
  for (const x of [...ci.made, ...ci.signed]) {
    const names = new Map<string, string>();
    for (const s of [...(x.authors ?? []), ...(x.signers ?? [])]) if (s.person_id !== person.id) names.set(s.person_id, s.name);
    for (const [id, name] of names) {
      const c = counts.get(id) ?? { id, name, n: 0 };
      c.n += 1;
      counts.set(id, c);
    }
  }
  return [...counts.values()].filter((c) => c.n >= 2)
    .sort((a, b) => b.n - a.n || a.name.localeCompare(b.name, 'fi')).slice(0, limit);
}

export interface Word { word: string; n: number }
interface Corpus { total: number; counts: Map<string, number>; speakers: Map<string, number>; regulars: number; byPerson: Map<string, { total: number; counts: Map<string, number>; speeches: number }> }

const WORD = /[\p{L}]+(?:-[\p{L}]+)*/gu;
const corpora = new Map<string, Corpus>();

/** Word counts over a city's speech transcripts, in all and per speaker. */
function corpus(cityId: string): Corpus {
  let c = corpora.get(cityId);
  if (c) return c;
  c = { total: 0, counts: new Map(), speakers: new Map(), regulars: 0, byPerson: new Map() };
  for (const s of speeches(cityId)) {
    const p = speaker(cityId, s.speaker_ref);
    if (!p) continue;
    let mine = c.byPerson.get(p.id);
    if (!mine) c.byPerson.set(p.id, mine = { total: 0, counts: new Map(), speeches: 0 });
    mine.speeches += 1;
    // interjections in brackets are other people's words
    for (const w of s.text.replace(/\[[^\]]*\]/g, ' ').toLocaleLowerCase('fi').match(WORD) ?? []) {
      if (w.length < 5) continue;
      c.total += 1;
      c.counts.set(w, (c.counts.get(w) ?? 0) + 1);
      mine.total += 1;
      mine.counts.set(w, (mine.counts.get(w) ?? 0) + 1);
    }
  }
  // how many regular speakers use each word: words most of them use are the council's, not anyone's
  for (const mine of c.byPerson.values()) {
    if (mine.speeches < MIN_SPEECHES) continue;
    c.regulars += 1;
    for (const w of mine.counts.keys()) c.speakers.set(w, (c.speakers.get(w) ?? 0) + 1);
  }
  corpora.set(cityId, c);
  return c;
}

/** The fewest speeches before distinctive words are shown: fewer gives noise, not a profile. */
export const MIN_SPEECHES = 5;
/** Words used by more than this share of regular speakers are left out (valtuutettu, esiin, melko…). */
const SHARED_WORD = 0.25;

/**
 * Words the person uses more than other speakers, by the weighted log-odds ratio with an
 * informative Dirichlet prior (Monroe, Colaresi & Quinn 2008), the rest of the city's transcripts
 * as the background, leaving out words a quarter or more of the regular speakers use. Word forms are counted as printed; Finnish inflection is not folded.
 */
export function distinctiveWords(person: Person, limit = 20): Word[] {
  const c = corpus(person.city);
  const mine = c.byPerson.get(person.id);
  if (!mine || mine.speeches < MIN_SPEECHES) return [];
  const restTotal = c.total - mine.total;
  if (restTotal <= 0) return [];
  const a0 = c.total;
  const scored: { word: string; n: number; z: number }[] = [];
  for (const [w, n] of mine.counts) {
    if (n < 3 || (c.speakers.get(w) ?? 0) > SHARED_WORD * c.regulars) continue;
    const all = c.counts.get(w)!;
    const rest = all - n;
    const aw = all; // prior: the word's count over all speakers
    const l1 = Math.log((n + aw) / (mine.total + a0 - n - aw));
    const l2 = Math.log((rest + aw) / (restTotal + a0 - rest - aw));
    const z = (l1 - l2) / Math.sqrt(1 / (n + aw) + 1 / (rest + aw));
    if (z > 1.96) scored.push({ word: w, n, z });
  }
  return scored.sort((a, b) => b.z - a.z || b.n - a.n).slice(0, limit).map(({ word, n }) => ({ word, n }));
}

export interface ActivityFigures { attendance?: { present: number; listed: number }; groupLine?: { with: number; total: number } }

/** Council attendance and how often the person voted with their group's majority. */
export function activityFigures(cityId: string, rec: { votes: { choice: Choice; against: boolean; row: VoteRow; group?: string }[]; attendance: Map<string, { present: number; listed: number }> }): ActivityFigures {
  const councilId = councilBody(cityId)?.id;
  const attendance = councilId ? rec.attendance.get(councilId) : undefined;
  let withGroup = 0;
  let total = 0;
  for (const v of rec.votes) {
    if (v.row.meeting.body_id !== councilId || !cast(v.choice) || !v.group) continue;
    const m = majorityOf(v.row).find((g) => g.group === v.group);
    if (!m || m.choice === 'split' || m.choice === 'poissa') continue;
    total += 1;
    if (!v.against) withGroup += 1;
  }
  return { attendance, groupLine: total ? { with: withGroup, total } : undefined };
}

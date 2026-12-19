// The noticeboard (ilmoitustaulu) and the meeting calendar (kalenteri): every dated event of a
// municipality as one stream. Meetings (an agenda out, decisions or minutes out), votes, council
// initiatives filed or answered, and municipal initiatives published or sent. Built from the data
// alone, never from the build time, so a rebuild without new data writes the same bytes; what is
// "today" or "upcoming" is decided in the reader's browser.
import { bodies, bodyName, cities, itemUrl, meetingFiles, meetingUrl, voteOutcome, type MeetingFile } from './data';
import { meetingBrief, summaryVariants } from './briefs';
import { councilInitiatives, councilInitiativesUrl, initiativeAnchor } from './councilInitiatives';
import { initiatives, initiativeUrl } from './initiatives';

/** Opening formalities are on every agenda; they are not what a meeting is about. */
export const FORMAL = /kokouksen (avaa|laillisuu|päätösvaltai)|laillisuus ja päätösvaltaisuus|pöytäkirjan tarkast|esityslistan hyväksy|työjärjestyks|ilmoitusasi|läsnäolo|kokouksen järjestäytym|sihteerin valinta|tiedoksi saatet/i;

const clip = (s: string, n = 120) => (s.length > n ? `${s.slice(0, n - 1).trimEnd()}…` : s);

/** Up to three main points of a meeting: its brief's highlights, else the voted and other items. */
export function meetingPoints(mf: MeetingFile, locale: string, max = 3): { text: string; lang: string }[] {
  const brief = meetingBrief(mf.meeting.id, mf.meeting.stage);
  const v = brief ? summaryVariants(brief, locale)[0] : undefined;
  if (v?.highlights?.length) return v.highlights.slice(0, max).map((text) => ({ text, lang: v.lang }));
  const items = [...mf.items].sort((a, b) => a.ordinal - b.ordinal);
  const voted = items.filter((i) => i.votes.length);
  const rest = items.filter((i) => !i.votes.length && !FORMAL.test(i.title));
  return [...voted, ...rest].slice(0, max).map((i) => ({ text: clip(i.title), lang: 'fi' }));
}

/** Body kinds folded into the three groups readers filter by. */
export type KindGroup = 'main' | 'committee' | 'other';
export function kindGroup(kind: string | undefined): KindGroup {
  if (kind === 'council' || kind === 'board') return 'main';
  if (kind === 'committee' || kind === 'section') return 'committee';
  return 'other';
}

export type NoticeKind = 'agenda' | 'minutes' | 'vote' | 'ciFiled' | 'ciAnswered' | 'klPublished' | 'klSent';
/** What a reader filters the board by. */
export type NoticeGroup = 'meetings' | 'votes' | 'council' | 'citizens';
export const NOTICE_GROUP: Record<NoticeKind, NoticeGroup> = {
  agenda: 'meetings', minutes: 'meetings', vote: 'votes', ciFiled: 'council', ciAnswered: 'council',
  klPublished: 'citizens', klSent: 'citizens',
};

export interface Notice {
  /** Stable key, for ordering and anchors. */
  key: string;
  date: string; city: string; kind: NoticeKind;
  title: string; titleLang?: string;
  /** Site path (Finnish) or an absolute URL. `shared`: an item page, built once at its Finnish path. */
  href: string; shared?: boolean; external?: boolean;
  /** The body that met, or that handled the matter. */
  body?: string; bodyGroup?: KindGroup;
  stage?: 'agenda' | 'decisions' | 'minutes'; time?: string;
  items?: number; votes?: number; points?: { text: string; lang: string }[];
  score?: { jaa: number; ei: number; tyhja: number; poissa: number; outcome: 'jaa' | 'ei' | 'tie'; more: number };
  /** Supporters of a municipal initiative, signers of a council initiative. */
  people?: number;
}

const order = (a: Notice, b: Notice) => b.date.localeCompare(a.date) || a.city.localeCompare(b.city)
  || KIND_ORDER.indexOf(a.kind) - KIND_ORDER.indexOf(b.kind) || a.key.localeCompare(b.key, 'fi', { numeric: true });
const KIND_ORDER: NoticeKind[] = ['agenda', 'minutes', 'vote', 'ciAnswered', 'ciFiled', 'klSent', 'klPublished'];

const cache = new Map<string, Notice[]>();

/** Every notice of one municipality, newest first. Meeting points are in `locale`'s brief language. */
export function cityNotices(cityId: string, locale: string): Notice[] {
  const ck = `${cityId}:${locale}`;
  if (cache.has(ck)) return cache.get(ck)!;
  const kinds = new Map(bodies(cityId).map((b) => [b.id, b.kind]));
  const out: Notice[] = [];
  for (const mf of meetingFiles(cityId)) {
    const m = mf.meeting;
    const items = [...mf.items].sort((a, b) => a.ordinal - b.ordinal);
    const nVotes = items.reduce((k, i) => k + i.votes.length, 0);
    const group = kindGroup(kinds.get(m.body_id));
    out.push({
      key: m.id, date: m.date, city: cityId, kind: m.stage === 'agenda' ? 'agenda' : 'minutes',
      title: bodyName(m.body_id), href: meetingUrl(m), body: bodyName(m.body_id), bodyGroup: group,
      stage: m.stage, time: m.start_time, items: items.length, votes: nVotes, points: meetingPoints(mf, locale),
    });
    if (m.stage !== 'minutes') continue;
    for (const item of items) {
      if (!item.votes.length) continue;
      const vs = [...item.votes].sort((a, b) => a.ordinal - b.ordinal);
      const v = vs[vs.length - 1];
      out.push({
        key: item.id, date: m.date, city: cityId, kind: 'vote', title: clip(item.title, 160), titleLang: 'fi',
        href: itemUrl(item), shared: true, body: bodyName(m.body_id), bodyGroup: group,
        score: { ...v.counts, outcome: voteOutcome(v), more: vs.length - 1 },
      });
    }
  }
  for (const x of councilInitiatives(cityId)) {
    const href = `${councilInitiativesUrl(cityId)}#${initiativeAnchor(x)}`;
    const signers = (x.others ?? 0) + Math.max(1, x.authors?.length ?? 0);
    const filed = x.events.find((e) => e.kind === 'filed');
    const date = x.filed ?? filed?.date;
    if (date) {
      out.push({ key: `${x.id}#filed`, date, city: cityId, kind: 'ciFiled', title: clip(x.title, 160), titleLang: 'fi', href,
        body: filed ? bodyName(filed.body_id) : undefined, people: x.others !== undefined ? signers : undefined });
    }
    const answer = x.events.filter((e) => e.kind === 'answer').at(-1);
    if (x.answered || answer) {
      out.push({ key: `${x.id}#answered`, date: x.answered ?? answer!.date, city: cityId, kind: 'ciAnswered', title: clip(x.title, 160), titleLang: 'fi',
        href, body: answer ? bodyName(answer.body_id) : undefined });
    }
  }
  for (const x of initiatives(cityId)) {
    const href = initiativeUrl(x, locale);
    if (x.publish_date) out.push({ key: `kl${x.id}#p`, date: x.publish_date, city: cityId, kind: 'klPublished', title: clip(x.name, 160), href, external: true, people: x.participants });
    if (x.sent_date) out.push({ key: `kl${x.id}#s`, date: x.sent_date, city: cityId, kind: 'klSent', title: clip(x.name, 160), href, external: true, people: x.participants });
  }
  const sorted = out.sort(order);
  cache.set(ck, sorted);
  return sorted;
}

/** Days before the newest notice that a board shows. */
const daysBefore = (iso: string, days: number) => new Date(Date.parse(`${iso}T12:00:00Z`) - days * 864e5).toISOString().slice(0, 10);

/** One municipality's board: the last `days` days of notices up to the newest, at most `max`. */
export function cityBoard(cityId: string, locale: string, days = 42, max = 240): Notice[] {
  const all = cityNotices(cityId, locale);
  if (!all.length) return [];
  const from = daysBefore(all[0].date, days);
  return all.filter((n) => n.date >= from).slice(0, max);
}

/** The board of every followed municipality: the last `days` days up to the newest notice. */
export function nationalBoard(locale: string, days = 14, max = 900): Notice[] {
  const all = cities().filter((c) => c.enabled).flatMap((c) => cityNotices(c.id, locale));
  if (!all.length) return [];
  const newest = all.reduce((d, n) => (n.date > d ? n.date : d), '');
  const from = daysBefore(newest, days);
  return all.filter((n) => n.date >= from).sort(order).slice(0, max);
}

/** Notices grouped by day, newest day first. */
export function byDay(list: Notice[]): { date: string; notices: Notice[] }[] {
  const days = new Map<string, Notice[]>();
  for (const n of list) days.set(n.date, [...(days.get(n.date) ?? []), n]);
  return [...days].map(([date, notices]) => ({ date, notices }));
}

export interface CalMeeting {
  date: string; time?: string; end?: string; body: string; group: KindGroup; stage: 'agenda' | 'decisions' | 'minutes';
  href: string; items: number; votes: number; location?: string; id: string;
}

/** Every meeting of a municipality for its calendar, in date and time order. */
export function calendarMeetings(cityId: string): CalMeeting[] {
  const kinds = new Map(bodies(cityId).map((b) => [b.id, b.kind]));
  return meetingFiles(cityId).map(({ meeting: m, items }) => ({
    id: m.id, date: m.date, time: m.start_time, end: m.end_time, body: bodyName(m.body_id), group: kindGroup(kinds.get(m.body_id)),
    stage: m.stage, href: meetingUrl(m), items: items.length, votes: items.reduce((k, i) => k + i.votes.length, 0),
    location: m.location,
  })).sort((a, b) => a.date.localeCompare(b.date) || (a.time ?? '').localeCompare(b.time ?? '')
    || a.body.localeCompare(b.body, 'fi') || a.id.localeCompare(b.id));
}

/** Months (yyyy-mm) a calendar page shows: the 12 months up to the newest meeting's month, and
 * any later month with a meeting. */
export function calendarMonths(list: CalMeeting[], back = 12): string[] {
  if (!list.length) return [];
  const last = list[list.length - 1].date.slice(0, 7);
  const [y, m] = last.split('-').map(Number);
  const out: string[] = [];
  for (let i = back - 1; i >= 0; i--) {
    const d = new Date(Date.UTC(y, m - 1 - i, 1));
    out.push(d.toISOString().slice(0, 7));
  }
  return out;
}

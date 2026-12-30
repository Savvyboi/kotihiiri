// One municipality's meetings as an iCalendar subscription (/{city}/kalenteri.ics, RFC 5545):
// the twelve months up to the newest meeting, the same as the calendar page. Times are Finnish
// local time; a meeting without a start time is an all-day event. DTSTAMP is the meeting's own
// date, not the build time, so a rebuild without new meetings writes the same bytes.
import type { APIRoute } from 'astro';
import { places, meetingFiles, type City } from '../../lib/data';
import { calendarMeetings, calendarMonths } from '../../lib/notices';
import { localePath } from '../../i18n';
import { canonicalOrigin, unbase } from '../../lib/seo';

export function getStaticPaths() {
  return places().filter((c) => meetingFiles(c.id).length).map((c) => ({ params: { city: c.id }, props: { city: c } }));
}

const STAGE: Record<string, string> = { agenda: 'Esityslista', decisions: 'Päätöstiedote', minutes: 'Pöytäkirja' };
/** TEXT value escaping (RFC 5545 §3.3.11). */
const esc = (s: string) => s.replace(/\\/g, '\\\\').replace(/;/g, '\\;').replace(/,/g, '\\,').replace(/\r?\n/g, '\\n');
/** Lines longer than 75 octets are folded with CRLF + space (§3.1). */
function fold(line: string): string {
  const bytes = new TextEncoder().encode(line);
  if (bytes.length <= 75) return line;
  const out: string[] = [];
  let cur = '';
  let len = 0;
  for (const ch of line) {
    const n = new TextEncoder().encode(ch).length;
    if (len + n > (out.length ? 74 : 75)) { out.push(cur); cur = ''; len = 0; }
    cur += ch; len += n;
  }
  out.push(cur);
  return out.join('\r\n ');
}
const ymd = (iso: string) => iso.replaceAll('-', '');
const hm = (t: string) => `${t.replace(':', '').padStart(4, '0')}00`;
const nextDay = (iso: string) => new Date(Date.parse(`${iso}T12:00:00Z`) + 864e5).toISOString().slice(0, 10);
/** Two hours after `t` (hh:mm), capped at 23:59 the same day. */
function plus2h(t: string): string {
  const [h, m] = t.split(':').map(Number);
  const mins = Math.min(h * 60 + m + 120, 23 * 60 + 59);
  return `${String(Math.floor(mins / 60)).padStart(2, '0')}:${String(mins % 60).padStart(2, '0')}`;
}
const TIME = /^\d{1,2}:\d{2}$/;

// Europe/Helsinki: EET, EEST from the last Sunday of March 03:00 to the last Sunday of October 04:00.
const VTIMEZONE = [
  'BEGIN:VTIMEZONE', 'TZID:Europe/Helsinki',
  'BEGIN:DAYLIGHT', 'TZOFFSETFROM:+0200', 'TZOFFSETTO:+0300', 'TZNAME:EEST', 'DTSTART:19700329T030000', 'RRULE:FREQ=YEARLY;BYMONTH=3;BYDAY=-1SU', 'END:DAYLIGHT',
  'BEGIN:STANDARD', 'TZOFFSETFROM:+0300', 'TZOFFSETTO:+0200', 'TZNAME:EET', 'DTSTART:19701025T040000', 'RRULE:FREQ=YEARLY;BYMONTH=10;BYDAY=-1SU', 'END:STANDARD',
  'END:VTIMEZONE',
];

export const GET: APIRoute = ({ props }) => {
  const c = (props as { city: City }).city;
  const origin = canonicalOrigin();
  const all = calendarMeetings(c.id);
  const from = calendarMonths(all)[0] ?? '';
  const lines = [
    'BEGIN:VCALENDAR', 'VERSION:2.0', 'PRODID:-//Kotihiiri//Kokouskalenteri//FI', 'CALSCALE:GREGORIAN', 'METHOD:PUBLISH',
    `X-WR-CALNAME:${esc(`Kotihiiri: ${c.name_fi}`)}`, 'X-WR-TIMEZONE:Europe/Helsinki',
    `X-WR-CALDESC:${esc(`${c.name_fi}: toimielinten kokoukset`)}`, 'REFRESH-INTERVAL;VALUE=DURATION:PT12H',
    ...VTIMEZONE,
  ];
  for (const m of all.filter((x) => x.date.slice(0, 7) >= from)) {
    const url = `${origin}${unbase(localePath(m.href))}`;
    const desc = [`${STAGE[m.stage] ?? m.stage}: ${m.items} ${m.items === 1 ? 'asia' : 'asiaa'}${m.votes ? `, ${m.votes} ${m.votes === 1 ? 'äänestys' : 'äänestystä'}` : ''}.`, url].join('\n');
    lines.push('BEGIN:VEVENT', `UID:${m.id.replaceAll('/', '-')}@kotihiiri`, `DTSTAMP:${ymd(m.date)}T000000Z`);
    if (m.time && TIME.test(m.time)) {
      const end = m.end && TIME.test(m.end) && m.end.padStart(5, '0') > m.time.padStart(5, '0') ? m.end : plus2h(m.time);
      lines.push(`DTSTART;TZID=Europe/Helsinki:${ymd(m.date)}T${hm(m.time)}`, `DTEND;TZID=Europe/Helsinki:${ymd(m.date)}T${hm(end)}`);
    } else {
      lines.push(`DTSTART;VALUE=DATE:${ymd(m.date)}`, `DTEND;VALUE=DATE:${ymd(nextDay(m.date))}`);
    }
    lines.push(`SUMMARY:${esc(m.body)}`, `DESCRIPTION:${esc(desc)}`, `URL:${url}`);
    if (m.location) lines.push(`LOCATION:${esc(m.location)}`);
    lines.push('TRANSP:OPAQUE', 'END:VEVENT');
  }
  lines.push('END:VCALENDAR');
  return new Response(`${lines.map(fold).join('\r\n')}\r\n`, { headers: { 'Content-Type': 'text/calendar; charset=utf-8' } });
};

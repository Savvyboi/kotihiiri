// AI briefs of meetings, items and votes (PLAN.md §20), written by `kunta briefs` into
// data/{city}/briefs/{yyyy}.json — a few files per city, keyed by meeting id, so the site gains no
// files. An item brief is hidden once the item's text has changed since the brief was written.
// Every text is stored per language ({fi, sv, en}); `lang` is the minutes' own language, used when
// a translation is missing.
import fs from 'node:fs';
import { parseData } from './privacy';
import path from 'node:path';
import { DATA_DIR, type AgendaItem } from './data';

export const BRIEF_LANGS = ['fi', 'sv', 'en'] as const;
/** Text per language. Briefs written before 2026-11-27 hold a bare string in the source language. */
export type Texts<T> = Record<string, T> | T;

export interface ItemBrief { brief: Texts<string>; sha: string; votes?: Record<string, Texts<string>> }
export interface MeetingBrief {
  model: string; lang: string; stage: string; input_sha256: string;
  summary?: Texts<string>; highlights?: Texts<string[]>; items: Record<string, ItemBrief>;
}
/** One language's version of a brief. */
export interface Variant { lang: string; text: string; highlights?: string[] }

/**
 * Wording the models get wrong often enough to fix on the way in (kunta/briefs.py fix_terms does the
 * same for new briefs): Finnish "Ja tarkoitti" for "Jaa tarkoitti", the English texts leaving the
 * options in Finnish ("Ja meant", "Ei won"), and "Tulosbudjatti".
 */
export function fixTerms(text: string, lang: string): string {
  let s = text.replace(/\b([Tt])ulosbudjat(ti|in|ista|issa|ia)\b/g, '$1ulosbudjet$2');
  if (lang === 'fi') s = s.replace(/\bJa(?=(-puoli|-ääni|\s+(tarkoitti|voitti|sai|\d)))/g, 'Jaa');
  if (lang === 'en') s = s.replace(/\bJaa?\b(?!-)/g, 'Yes').replace(/\bEi\b(?!-)/g, 'No');
  return s;
}
const fixLeaf = (key: string, v: unknown) => {
  if (key !== 'fi' && key !== 'en') return v;
  if (typeof v === 'string') return fixTerms(v, key);
  if (Array.isArray(v)) return v.map((x) => (typeof x === 'string' ? fixTerms(x, key) : x));
  return v;
};

const cache = new Map<string, Map<string, MeetingBrief>>();

export function cityBriefs(cityId: string): Map<string, MeetingBrief> {
  let m = cache.get(cityId);
  if (m) return m;
  m = new Map();
  const dir = path.join(DATA_DIR, cityId, 'briefs');
  if (fs.existsSync(dir)) {
    for (const f of fs.readdirSync(dir).filter((n) => /^\d{4}\.json$/.test(n)).sort()) {
      const data = parseData<Record<string, MeetingBrief>>(fs.readFileSync(path.join(dir, f), 'utf8'), fixLeaf);
      for (const [id, b] of Object.entries(data)) m.set(id, b);
    }
  }
  cache.set(cityId, m);
  return m;
}

const cityOf = (id: string) => id.split('/')[0];

/** {lang: value} from a per-language field or a legacy bare value in `source`. */
export function byLang<T>(v: Texts<T> | undefined, source: string): Record<string, T> {
  if (v === undefined || v === null || v === '') return {};
  if (typeof v === 'object' && !Array.isArray(v)) return v as Record<string, T>;
  return { [source]: v as T };
}

/** The language to show for `locale`: the locale itself, else the minutes' language, else Finnish. */
export function pickLang(available: string[], locale: string, source: string): string | undefined {
  return [locale, source, 'fi', ...available].find((l) => available.includes(l));
}

/** Versions to render: every language (`locale` undefined, for pages built once and switched in the
 * browser) or the one for `locale`. */
function variantsOf(texts: Record<string, string>, source: string, locale?: string, hl: Record<string, string[]> = {}): Variant[] {
  const langs = BRIEF_LANGS.filter((l) => texts[l]) as string[];
  for (const l of Object.keys(texts)) if (!langs.includes(l) && texts[l]) langs.push(l);
  const use = locale === undefined ? langs : [pickLang(langs, locale, source)].filter((l): l is string => !!l);
  return use.map((l) => ({ lang: l, text: texts[l], highlights: hl[l] ?? [] }));
}

/** The meeting's brief, when it was written for the meeting's current stage. */
export function meetingBrief(meetingId: string, stage?: string): MeetingBrief | undefined {
  const b = cityBriefs(cityOf(meetingId)).get(meetingId);
  return b && (!stage || b.stage === stage) ? b : undefined;
}

export function summaryVariants(b: MeetingBrief, locale?: string): Variant[] {
  return variantsOf(byLang(b.summary, b.lang), b.lang, locale, byLang(b.highlights, b.lang));
}

/** The item's brief, unless the item changed after it was written. */
export function itemBrief(item: AgendaItem): ItemBrief | undefined {
  const b = cityBriefs(cityOf(item.meeting_id)).get(item.meeting_id)?.items[String(item.ordinal)];
  return b && b.sha === item.content_sha256 ? b : undefined;
}

const sourceLang = (item: AgendaItem) => meetingBrief(item.meeting_id)?.lang ?? 'fi';

export function itemVariants(item: AgendaItem, locale?: string): Variant[] {
  const b = itemBrief(item);
  return b ? variantsOf(byLang(b.brief, sourceLang(item)), sourceLang(item), locale) : [];
}

export function voteVariants(item: AgendaItem, voteOrdinal: number, locale?: string): Variant[] {
  const v = itemBrief(item)?.votes?.[String(voteOrdinal)];
  return v ? variantsOf(byLang(v, sourceLang(item)), sourceLang(item), locale) : [];
}

/** "nvidia/nemotron-nano-9b-v2:free" → "nemotron-nano-9b-v2" */
export function modelName(model: string): string {
  return model.split('/').pop()!.replace(/:free$/, '');
}

/** data/{city}/briefs/digest.json: recent decisions across the city's bodies (PLAN.md §20). */
export interface DigestPoint { title?: Texts<string>; text: Texts<string>; meeting_id?: string }
export interface CityDigest {
  model: string; lang: string; period_start: string; period_end: string;
  summary: Texts<string>; points: DigestPoint[]; meetings: string[]; input_sha256: string;
}

export function cityDigest(cityId: string): CityDigest | undefined {
  const p = path.join(DATA_DIR, cityId, 'briefs', 'digest.json');
  return fs.existsSync(p) ? parseData<CityDigest>(fs.readFileSync(p, 'utf8'), fixLeaf) : undefined;
}

/** The digest in one language: summary and points for `locale`, falling back like the briefs. */
export function digestIn(d: CityDigest, locale: string) {
  const summary = byLang(d.summary, d.lang);
  const lang = pickLang(Object.keys(summary).filter((l) => summary[l]), locale, d.lang) ?? d.lang;
  const points = d.points
    .map((p) => {
      const t = byLang(p.text, d.lang);
      const h = p.title ? byLang(p.title, d.lang) : {};
      // A title and a text from different languages would not read as one point.
      const l = t[lang] ? lang : d.lang;
      return { title: h[l], text: t[l], meeting_id: p.meeting_id };
    })
    .filter((p) => p.text);
  return { lang, summary: summary[lang] ?? '', points };
}

// Words in a paragraph before it is split for reading, and about how long each part runs.
const LONG_PARA = 70;
const PARA_WORDS = 45;
// Abbreviations a sentence does not end at ("esim. Helsingin", "ns. Kruunuvuori", "approx. 40").
const ABBREV = /(?:^|\s)(?:esim|ns|mm|ym|jne|nro|n|ks|milj|mrd|t|v|s|bl\.a|t\.ex|ca|approx|e\.g|i\.e|no|nr)\.$/i;

/** An AI text as paragraphs short enough to read. The model's own breaks are kept; a paragraph
 * over LONG_PARA words (briefs written before PROMPT_VERSION 6 are one block) is cut between
 * sentences into parts of about PARA_WORDS words, at most three sentences each. */
export function readableParas(text: string): string[] {
  const out: string[] = [];
  for (const para of text.split(/\n\s*\n/).map((p) => p.trim()).filter(Boolean)) {
    if (para.split(/\s+/).length <= LONG_PARA) { out.push(para); continue; }
    const sentences: string[] = [];
    for (const piece of para.split(/(?<=[.!?])\s+(?=["“”(]?[A-ZÅÄÖ0-9])/)) {
      const prev = sentences[sentences.length - 1];
      if (prev !== undefined && ABBREV.test(prev)) sentences[sentences.length - 1] = `${prev} ${piece}`;
      else sentences.push(piece);
    }
    let cur: string[] = [];
    let n = 0;
    for (const s of sentences) {
      cur.push(s);
      n += s.split(/\s+/).length;
      if (n >= PARA_WORDS || cur.length >= 3) { out.push(cur.join(' ')); cur = []; n = 0; }
    }
    if (cur.length) {
      // A one-sentence tail reads better joined to the paragraph before it.
      if (cur.length === 1 && n < 15 && out.length) out[out.length - 1] += ` ${cur[0]}`;
      else out.push(cur.join(' '));
    }
  }
  return out;
}

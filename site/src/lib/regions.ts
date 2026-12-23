// Region-only data of the wellbeing services counties (PLAN.md §23.4), read at build time from the
// files kunta/regions/ writes: campaign funding, procurement notices, finances (forecasts and
// actuals), THL indicators, and which municipalities belong to which region.
import fs from 'node:fs';
import { parseData } from './privacy';
import path from 'node:path';
import { DATA_DIR, cities, regions, inBuild, type City } from './data';
import membership from '../data/region-municipalities.json';
import mapData from '../data/municipality-map.json';

const readJson = <T>(p: string): T | undefined => (fs.existsSync(p) ? parseData<T>(fs.readFileSync(p, 'utf8')) : undefined);
const cache = new Map<string, unknown>();
function memo<T>(key: string, fn: () => T): T {
  if (!cache.has(key)) cache.set(key, fn());
  return cache.get(key) as T;
}

// ---- Member municipalities -------------------------------------------------------------------

export interface Member { code: string; name: string; city?: City }

interface MapMuni { code: string; name_fi: string; name_sv?: string; id?: string }
const mapMunis = () => (mapData as { municipalities: MapMuni[] }).municipalities;
const byCode = () => memo('byCode', () => new Map(mapMunis().map((m) => [m.code, m])));
// The map's entries carry our id where the municipality is in config/municipalities.yaml.
const codeOfId = () => memo('codeOfId', () => new Map(mapMunis().filter((m) => m.id).map((m) => [m.id!, m.code])));

/** Municipality name as Statistics Finland writes it, without "kunta" suffixes in the UI language. */
const muniLabel = (m: MapMuni, locale = 'fi') => ((locale === 'sv' && m.name_sv) || m.name_fi).replace(/ - .*$/, '').replace(/ kunta$/, '');

/** Municipalities of a region, by name, each with its page when the site follows it. */
export function regionMembers(regionId: string, locale = 'fi'): Member[] {
  const codes = (membership.regions as Record<string, string[]>)[regionId] ?? [];
  return codes.map((code) => {
    const m = byCode().get(code);
    const c = m?.id ? cities().find((x) => x.id === m.id) : undefined;
    return { code, name: m ? muniLabel(m, locale) : code, city: c };
  }).sort((a, b) => a.name.localeCompare(b.name, locale));
}

/** municipality code → region id ('helsinki' for Helsinki itself, 'aland' for Åland). */
export function regionOfCode(): Map<string, string> {
  return memo('regionOfCode', () => {
    const m = new Map<string, string>();
    for (const [r, codes] of Object.entries(membership.regions as Record<string, string[]>)) for (const c of codes) m.set(c, r);
    for (const c of membership.self.helsinki) m.set(c, 'helsinki');
    for (const c of membership.aland) m.set(c, 'aland');
    return m;
  });
}

/** The region a municipality belongs to; undefined for Helsinki and Åland. */
export function regionOfMunicipality(c: City): City | undefined {
  const code = codeOfId().get(c.id);
  const r = code ? regionOfCode().get(code) : undefined;
  return r ? regions().find((x) => x.id === r) : undefined;
}

// ---- Campaign funding (aluevaalit 2025) -----------------------------------------------------------

export interface FundingPerson {
  name: string; first_names: string; surname: string; person_id: string; party?: string; result: 'elected' | 'deputy';
  number?: string; support_group?: string | null; filed?: string; late?: boolean;
  costs_total: number; funding_total: number; costs: [string, number][]; funding: [string, number][];
  donors: { donor: string; amount: number; kind?: string }[];
}
export interface FundingFile { election: string; region: string; source: string; threshold: number; files: Record<string, string>; people: FundingPerson[] }

export function fundingFile(regionId: string): FundingFile | undefined {
  return memo(`funding:${regionId}`, () => (inBuild(regionId) ? readJson<FundingFile>(path.join(DATA_DIR, regionId, 'funding.json')) : undefined));
}

export function fundingOf(regionId: string, personId: string): FundingPerson | undefined {
  return memo(`fundingBy:${regionId}`, () => new Map((fundingFile(regionId)?.people ?? []).map((p) => [p.person_id, p]))).get(personId);
}

/** The funding line's number in the disclosure form ("2.1 Rahoitus sisaltaa omia varoja yhteensa" →
 * "2.1"); the page names it from the dictionaries (fund.src.2_1 …). */
export const fundingCode = (s: string) => (s.match(/^(2\.\d)\b/)?.[1] ?? '').replace('.', '_');

/** Cost lines as the CSV prints them, with the Finnish letters it leaves out put back. */
export function costLabel(s: string): string {
  return s.replace('Sanoma- ilmaisjakelu-', 'Sanoma-, ilmaisjakelu-').replace('viestintavalineet', 'viestintävälineet');
}

// ---- Procurement ------------------------------------------------------------------------------

export interface Notice {
  source: 'hilma' | 'ted'; id: string; date: string; title: string; title_sv?: string; description?: string; type: string;
  status?: 'open' | 'closed' | 'awarded' | 'planned' | 'cancelled' | 'other'; procedure?: string; buyer?: string;
  value?: number; awarded?: number; currency?: string; cpv?: string; deadline?: string; winners?: string[]; lots?: number;
  bids?: number; corrigendum?: boolean; url: string; items?: string[];
}
export interface ProcurementFile { region: string; business_id: string; sources: Record<string, string>; notices: Notice[] }

export function procurement(regionId: string): ProcurementFile | undefined {
  return memo(`proc:${regionId}`, () => (inBuild(regionId) ? readJson<ProcurementFile>(path.join(DATA_DIR, regionId, 'procurement.json')) : undefined));
}

/** item id → notices matched to it (a suggestion, PLAN.md §23.4). */
export function noticesByItem(regionId: string): Map<string, Notice[]> {
  return memo(`procItems:${regionId}`, () => {
    const m = new Map<string, Notice[]>();
    for (const n of procurement(regionId)?.notices ?? []) for (const i of n.items ?? []) m.set(i, [...(m.get(i) ?? []), n]);
    return m;
  });
}

/** Winner names without the business id: "GE Healthcare Finland Oy (1897064-6)" → "GE Healthcare Finland Oy". */
export const winnerName = (w: string) => w.replace(/\s*\(\d{7}-\d\)\s*$/, '');

// ---- Finances (forecasts and actuals, HTPE and HHKNR) -------------------------------------------

export interface FinanceReport { key: string; report: 'HTPE' | 'HHKNR'; period: string; stage: string; approved: string; source_url: string; values: Record<string, number> }
export function finances(regionId: string): FinanceReport[] {
  return memo(`fin:${regionId}`, () => readJson<{ reports: FinanceReport[] }>(path.join(DATA_DIR, regionId, 'finances.json'))?.reports ?? []);
}

// ---- THL indicators ---------------------------------------------------------------------------

export interface Indicator {
  id: number; key: string; topic: string; decimals: number | null; organization: string; url: string;
  title: Record<'fi' | 'sv' | 'en', string>; data: Record<string, Record<string, number>>;
}
export interface IndicatorFile { source: string; licence: string; indicators: Indicator[] }

export function indicatorFile(): IndicatorFile | undefined {
  return memo('indicators', () => readJson<IndicatorFile>(path.join(DATA_DIR, 'alueet', 'indicators.json')));
}

/** Topics in the order the region page shows them. */
export const IND_TOPICS = ['access', 'health', 'use', 'elderly', 'families', 'income'];

/** An indicator's newest year for a region, the year before, and where the region stands among all. */
export function indicatorValue(ind: Indicator, regionId: string) {
  const series = ind.data[regionId] ?? {};
  const years = Object.keys(series).sort();
  const year = years.at(-1);
  if (!year) return undefined;
  const v = series[year];
  const prevYear = years.at(-2);
  const all = Object.values(ind.data).map((s) => s[year]).filter((x): x is number => typeof x === 'number').sort((a, b) => a - b);
  const n = all.length;
  const median = n ? (n % 2 ? all[(n - 1) / 2] : (all[n / 2 - 1] + all[n / 2]) / 2) : undefined;
  return { year: Number(year), v, prev: prevYear ? series[prevYear] : undefined, prevYear: prevYear ? Number(prevYear) : undefined, median, n,
    rank: all.filter((x) => x > v + 1e-9).length + 1 };
}

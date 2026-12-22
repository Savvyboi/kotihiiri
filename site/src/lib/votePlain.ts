// "What happened?": one plain-language sentence for a vote, from its jaa/ei labels and result.
// Council votes are often procedural: "Ei" can mean sending an item back for more work rather than
// rejecting it, and a toivomusponsi asks for follow-up without changing the decision. The labels the
// minutes print say which kind of vote it was; this reads them and picks a sentence (i18n keys
// vote.plain.*) and the glossary entry that explains the term (/sanasto/#…).
import type { VoteEvent } from './data';
import { voteOutcome } from './data';

export type PlainKind = 'return' | 'table' | 'ponsi' | 'reject' | 'amend' | 'plain' | 'tie';
export interface Plain {
  /** i18n key of the sentence. */
  key: string;
  /** Vars for the key: `@vote.jaa` style references are translated too (T.astro). */
  vars: Record<string, string>;
  /** Glossary anchor on /sanasto/ for the procedure, if any. */
  term?: string;
}

const RE = {
  return: /palaut|återremit|återremiss|remitt/,
  table: /pöydälle|bordlägg/,
  ponsi: /ponsi|ponne|ponnen|kläm/,
  reject: /hylk|hylätä|förkast|avslå/,
  against: /vastust|vastaan|hylk|förkast|mot\b/,
  base: /pohja|esitys|esittelijä|ehdotus\b|ehdotuksen mukai|päätösehdotus|kaupunginhallituksen|lautakunnan|förslag|föredragand|grundförslag/,
  change: /muutos|muuto|vastaehdotus|vastaesitys|lisäys|ändring|motförslag|tillägg/,
};

/** Which side ('jaa' | 'ei') carries a label matching `re`, if exactly one does. */
function sideOf(jaa: string, ei: string, re: RegExp): 'jaa' | 'ei' | undefined {
  const j = re.test(jaa), e = re.test(ei);
  return j && !e ? 'jaa' : e && !j ? 'ei' : undefined;
}

export function voteKind(v: Pick<VoteEvent, 'jaa_label' | 'ei_label'>): { kind: Exclude<PlainKind, 'tie'>; side?: 'jaa' | 'ei' } {
  const jaa = (v.jaa_label ?? '').toLowerCase();
  const ei = (v.ei_label ?? '').toLowerCase();
  const ret = sideOf(jaa, ei, RE.return);
  if (ret) return { kind: 'return', side: ret };
  const tab = sideOf(jaa, ei, RE.table);
  if (tab) return { kind: 'table', side: tab };
  if (RE.ponsi.test(jaa) || RE.ponsi.test(ei)) {
    // "Ponsi" on one side and "vastustaa" on the other, or "hyväksyminen" against "hylkääminen".
    const no = sideOf(jaa, ei, RE.against);
    if (no) return { kind: 'ponsi', side: no === 'jaa' ? 'ei' : 'jaa' };
    const yes = sideOf(jaa, ei, RE.ponsi);
    if (yes) return { kind: 'ponsi', side: yes };
  }
  // "Pohjaesitys: oikaisuvaatimuksen hylkääminen" rejects an appeal: that is the proposal itself.
  const rej = sideOf(jaa, ei, RE.reject);
  if (rej && !/pohja|esittelijä|päätösehdotus|grundförslag|föredragand/.test(rej === 'jaa' ? jaa : ei)) return { kind: 'reject', side: rej };
  const base = sideOf(jaa, ei, RE.base);
  const change = sideOf(jaa, ei, RE.change);
  if (base && (!change || change !== base)) return { kind: 'amend', side: base };
  if (change) return { kind: 'amend', side: change === 'jaa' ? 'ei' : 'jaa' };
  return { kind: 'plain' };
}

/** Close a quotation the minutes' label leaves open ('Hiltunen: "Lautakunta päättää…'), so a
 * clipped label never ends inside quotes. */
export function balanceQuotes(s: string): string {
  const straight = (s.match(/"/g) ?? []).length;
  const open = (s.match(/[“„]/g) ?? []).length, close = (s.match(/”/g) ?? []).length;
  if (straight % 2 === 1) return `${s}"`;
  if (open > close || (open === 0 && close % 2 === 1)) return `${s}”`;
  return s;
}

/** The sentence for one vote. `side` of a procedural kind is the side that proposed the procedure
 * (sending back, tabling, the ponsi, rejecting), or for 'amend' the original proposal. */
export function votePlain(v: VoteEvent): Plain | undefined {
  const outcome = voteOutcome(v);
  if (outcome === 'tie') return { key: 'vote.plain.tie', vars: {} };
  const { kind, side } = voteKind(v);
  const won = side === outcome;
  const label = outcome === 'jaa' ? v.jaa_label : v.ei_label;
  switch (kind) {
    case 'return': return { key: won ? 'vote.plain.return.yes' : 'vote.plain.return.no', vars: { choice: `@vote.${outcome}` }, term: 'palautus' };
    case 'table': return { key: won ? 'vote.plain.table.yes' : 'vote.plain.table.no', vars: { choice: `@vote.${outcome}` }, term: 'poydalle' };
    case 'ponsi': return { key: won ? 'vote.plain.ponsi.yes' : 'vote.plain.ponsi.no', vars: { choice: `@vote.${outcome}` }, term: 'toivomusponsi' };
    case 'reject': return { key: won ? 'vote.plain.reject.yes' : 'vote.plain.reject.no', vars: { choice: `@vote.${outcome}` }, term: 'hylkays' };
    case 'amend': return { key: won ? 'vote.plain.amend.base' : 'vote.plain.amend.change', vars: { choice: `@vote.${outcome}` }, term: 'vastaehdotus' };
    default: return label?.replace(/[\s\-–—•.,;:]/g, '') ? { key: 'vote.plain.plain', vars: { choice: `@vote.${outcome}`, label: balanceQuotes(label.replace(/^[\s\-–—•]+/, '').replace(/[\s.,;:]+$/, '')) } } : undefined;
  }
}

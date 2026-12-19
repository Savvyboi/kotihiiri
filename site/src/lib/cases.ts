// "Asian kulku": every agenda item of a municipality that shares a case number (diaarinumero),
// oldest first, so an item page can show the case's path from committee to board to council.
// Also the largest euro sum an item's decision or proposal mentions, for its at-a-glance box.
import { bodyName, decisionText, itemUrl, meetingFiles, voteOutcome, type AgendaItem, type Meeting } from './data';
import { decisionOutcome, type Outcome } from './structure';

export interface CaseStep { id: string; url: string; body: string; date: string; stage: Meeting['stage']; outcome?: Outcome; vote?: { jaa: number; ei: number; won: string } }

const MAX_STEPS = 10;
const cache = new Map<string, Map<string, CaseStep[]>>();
const norm = (s: string) => s.replace(/\s+/g, ' ').trim().toUpperCase();

export function caseChains(cityId: string): Map<string, CaseStep[]> {
  let out = cache.get(cityId);
  if (out) return out;
  out = new Map();
  for (const { meeting, items } of meetingFiles(cityId)) {
    for (const item of items) {
      if (!item.case_number) continue;
      const v = item.votes[item.votes.length - 1];
      const step: CaseStep = {
        id: item.id, url: itemUrl(item), body: bodyName(meeting.body_id), date: meeting.date, stage: meeting.stage,
        outcome: decisionOutcome(decisionText(item)),
        vote: v ? { jaa: v.counts.jaa, ei: v.counts.ei, won: voteOutcome(v) } : undefined,
      };
      const k = norm(item.case_number);
      out.set(k, [...(out.get(k) ?? []), step]);
    }
  }
  for (const [k, list] of out) {
    // One step per item; the same item can appear as agenda and as minutes: keep the later stage.
    const byId = new Map<string, CaseStep>();
    for (const s of list) byId.set(s.id, s);
    const steps = [...byId.values()].sort((a, b) => a.date.localeCompare(b.date) || a.id.localeCompare(b.id));
    // Some case numbers are umbrellas (delegated decisions, yearly follow-up, a board's standing
    // matters) that gather dozens of unrelated items: those are not one case's path, so skip them.
    if (steps.length < 2 || steps.length > MAX_STEPS) out.delete(k); else out.set(k, steps);
  }
  cache.set(cityId, out);
  return out;
}

export function caseChain(cityId: string, item: AgendaItem): CaseStep[] | undefined {
  return item.case_number ? caseChains(cityId).get(norm(item.case_number)) : undefined;
}

/** The largest sum in euros the text mentions ("1 250 000 euroa", "3,4 milj. €", "12 miljoonaa euroa"). */
export function largestEuro(text: string | undefined): number | undefined {
  if (!text) return undefined;
  let best: number | undefined;
  const re = /(\d{1,3}(?:[ \u00a0.]\d{3})+|\d+)(?:,(\d+))?\s*(milj(?:\.|oonaa)?|mrd\.?|miljardia|tuhatta|t)?\s*(?:€|euroa|euron|eur\b)/gi;
  for (const m of text.matchAll(re)) {
    let n = Number(m[1].replace(/[ \u00a0.]/g, '')) + (m[2] ? Number(`0.${m[2]}`) : 0);
    const unit = (m[3] ?? '').toLowerCase();
    if (unit.startsWith('milj')) n *= 1e6;
    else if (unit.startsWith('mrd') || unit.startsWith('miljard')) n *= 1e9;
    else if (unit === 'tuhatta' || unit === 't') n *= 1e3;
    if (n >= 1000 && (best === undefined || n > best)) best = n;
  }
  return best;
}

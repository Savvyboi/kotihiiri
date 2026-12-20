// Flags for the votes page's quick filters (/aanestykset/, the spec's "smart presets"), computed
// at build time so the page stays static:
//   pl: the original proposal (pohjaesitys, the presenter's or the board's) lost, read from the
//       Jaa/Ei labels the way the plain-language sentence reads them (lib/votePlain.ts);
//   sp: at least one council group had members on both the Jaa and the Ei side.
import { allVotesRows, voteOutcome, type AllVotesRow, type PlaceKind } from './data';
import { ballotGroup } from './people';
import { voteKind } from './votePlain';

export function flaggedVotesRows(kind: PlaceKind = 'municipality'): AllVotesRow[] {
  return allVotesRows(({ meeting, vote }) => {
    const out: Partial<AllVotesRow> = {};
    const outcome = voteOutcome(vote);
    const k = voteKind(vote);
    if (k.kind === 'amend' && k.side && outcome !== 'tie' && outcome !== k.side) out.pl = 1;
    const city = meeting.body_id.split('/')[0];
    const sides = new Map<string, Set<string>>();
    for (const b of vote.ballots) {
      if (b.choice !== 'jaa' && b.choice !== 'ei') continue;
      const g = ballotGroup(city, b);
      if (!g) continue;
      const s = sides.get(g) ?? new Set();
      s.add(b.choice);
      sides.set(g, s);
    }
    if ([...sides.values()].some((s) => s.size === 2)) out.sp = 1;
    return out;
  }, kind);
}

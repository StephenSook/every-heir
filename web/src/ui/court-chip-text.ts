import { parseExactJson } from '../engine/rational';

type ChipFigure = { label: string; court: string | null; verdict: string; codes: string[]; ambiguous: boolean };
type ChipCase = { cite: string; verdict: string; figures: ChipFigure[] };
type ChipEvidence = {
  sealed: { decided_total: bigint; decided_matched: bigint; decided_mismatched: bigint; decided_refused: bigint };
  cases: ChipCase[];
};

// The figures a court decided: its own, or a claim it upheld. The sealed check scores only these.
// A claim it never decided, or a fact the opinion recounts, is not a finding.
export const decidedLabels: ReadonlySet<string> = new Set(["the court's own figure", 'claimed by the heirs and upheld']);

// An export title is the case name and a parenthesis ("Reed v. Norman (Ga. 1924)"); a citation
// is the case name and a reporter ("Reed v. Norman, 157 Ga. 183 (1924)"). The court check joins
// a family to its opinion by that name.
export const titleCaseName = (title: string) => title.replace(/ \([^()]*\)$/, '');
export const citeCaseName = (cite: string) => cite.replace(/, \d.*$/, '');

// Each figure once, in the record's order, with how many figures give it when more than one does.
function shareList(values: string[]) {
  const counts = new Map<string, number>();
  for (const value of values) counts.set(value, (counts.get(value) ?? 0) + 1);
  return [...counts].map(([value, count]) => count > 1 ? `${count} shares of ${value}` : value).join(', ');
}

// One court family's own result, from the figures the check page lists for it, in the chip's
// order: wrong first, then matched, then refused with the engine's reasons. A figure the record
// marks as uncertain in date may not describe the holdings compared (Roach's 1/6 is the share a
// son deeded away in 1993), so it is stated, not matched, as the land's court rows say. The
// development case (Reed) was not part of the sealed test, so the chip names it as its own check.
export function caseResultText({ figures }: Pick<ChipCase, 'figures'>, set = 'held-out') {
  const decided = figures.filter(({ label, court }) => decidedLabels.has(label) && court !== null);
  const label = set === 'development' ? 'Development check' : 'This case';
  if (!decided.length) return `${label}: no court figure to check`;
  const compared = decided.filter(({ ambiguous }) => !ambiguous);
  const values = (verdict: string) => shareList(compared.filter((figure) => figure.verdict === verdict).map(({ court }) => court!));
  const reasons = [...new Set(compared.filter(({ verdict }) => verdict === 'refused')
    .flatMap(({ codes }) => codes))].map((code) => code.replaceAll('_', ' ')).join(', ');
  const stated = shareList(decided.filter(({ ambiguous }) => ambiguous).map(({ court }) => court!));
  const parts = [
    values('mismatched') && `${values('mismatched')} wrong`,
    values('matched') && `${values('matched')} matched`,
    values('refused') && `${values('refused')} refused${reasons ? ` (${reasons})` : ''}`,
    stated && `${stated} stated in the opinion`,
  ].filter(Boolean);
  return `${label}: ${parts.join(', ')}`;
}

// Short, beside the answer: the check page gives the full line, with the refused figures. A pure
// function of the committed results (web/scripts/court-evidence.py), so the build's prerendered
// page and the app say the same words. With a court family it leads with that case.
export function courtChipText(rawEvidence: string, family?: { title: string; set: string }) {
  const { sealed, cases } = parseExactJson(rawEvidence) as ChipEvidence;
  // Wrong first: what the check found. Then what matched, and what the engine refused with a
  // reason instead of guessing. These are the sealed test's counts, whichever family is on screen.
  const counts = `Sealed court check: ${sealed.decided_mismatched} wrong, ${sealed.decided_matched} matched, `
    + `${sealed.decided_refused} refused with a reason`;
  const courtCase = family && cases.find(({ cite }) => citeCaseName(cite) === titleCaseName(family.title));
  return courtCase ? `${caseResultText(courtCase, family.set)} · ${counts}` : counts;
}

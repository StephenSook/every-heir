import { parseExactJson } from '../engine/rational';

type ChipFigure = { label: string; court: string | null; verdict: string; codes: string[] };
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

// One court family's own result, from the figures the check page lists for it, in the chip's
// order: wrong first, then matched, then refused with the engine's reasons. Each figure once.
export function caseResultText({ figures }: Pick<ChipCase, 'figures'>) {
  const decided = figures.filter(({ label, court }) => decidedLabels.has(label) && court !== null);
  if (!decided.length) return 'This case: no court figure to check';
  const values = (verdict: string) => [...new Set(decided.filter((figure) => figure.verdict === verdict)
    .map(({ court }) => court))].join(', ');
  const reasons = [...new Set(decided.filter(({ verdict }) => verdict === 'refused')
    .flatMap(({ codes }) => codes))].map((code) => code.replaceAll('_', ' ')).join(', ');
  const parts = [
    values('mismatched') && `${values('mismatched')} wrong`,
    values('matched') && `${values('matched')} matched`,
    values('refused') && `${values('refused')} refused${reasons ? ` (${reasons})` : ''}`,
  ].filter(Boolean);
  return `This case: ${parts.join(', ')}`;
}

// Short, beside the answer: the check page gives the full line, with the refused figures. A pure
// function of the committed results (web/scripts/court-evidence.py), so the build's prerendered
// page and the app say the same words. With a court family's title it leads with that case.
export function courtChipText(rawEvidence: string, title?: string) {
  const { sealed, cases } = parseExactJson(rawEvidence) as ChipEvidence;
  // Wrong first: what the check found. Then what matched, and what the engine refused with a
  // reason instead of guessing.
  const counts = `Court check: ${sealed.decided_mismatched} wrong, ${sealed.decided_matched} matched, `
    + `${sealed.decided_refused} refused with a reason`;
  const courtCase = title === undefined ? undefined : cases.find(({ cite }) => citeCaseName(cite) === titleCaseName(title));
  return courtCase ? `${caseResultText(courtCase)} · ${counts}` : counts;
}

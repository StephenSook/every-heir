import { parseExactJson } from '../engine/rational';

// Short, beside the answer: the check page gives the full line, with the refused figures. A pure
// function of the committed results (web/scripts/court-evidence.py), so the build's prerendered
// page and the app say the same words.
export function courtChipText(rawEvidence: string) {
  const { sealed } = parseExactJson(rawEvidence) as {
    sealed: { decided_total: bigint; decided_matched: bigint; decided_mismatched: bigint; decided_refused: bigint };
  };
  // Wrong first: what the check found. Then what matched, and what the engine refused with a
  // reason instead of guessing.
  return `Court check: ${sealed.decided_mismatched} wrong, ${sealed.decided_matched} matched, `
    + `${sealed.decided_refused} refused with a reason`;
}

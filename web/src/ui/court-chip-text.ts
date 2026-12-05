import { parseExactJson } from '../engine/rational';

// Short, beside the answer: the check page gives the full line, with the refused figures. A pure
// function of the committed results (web/scripts/court-evidence.py), so the build's prerendered
// page and the app say the same words.
export function courtChipText(rawEvidence: string) {
  const { sealed } = parseExactJson(rawEvidence) as {
    sealed: { decided_total: bigint; decided_matched: bigint; decided_mismatched: bigint; decided_refused: bigint };
  };
  return `Court check: ${sealed.decided_matched} of ${sealed.decided_total} matched, ${sealed.decided_mismatched} wrong`;
}

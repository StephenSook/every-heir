import rawEvidence from '../evidence/court.json?raw';
import { parseExactJson } from '../engine/rational';

// The sealed court check's counts, from the committed results (web/scripts/court-evidence.py).
const { sealed } = parseExactJson(rawEvidence) as {
  sealed: { decided_total: bigint; decided_matched: bigint; decided_mismatched: bigint; decided_refused: bigint };
};

// Short, beside the answer: the check page gives the full line, with the refused figures.
export const courtChip = `Court check: ${sealed.decided_matched} of ${sealed.decided_total} matched, ${sealed.decided_mismatched} wrong`;

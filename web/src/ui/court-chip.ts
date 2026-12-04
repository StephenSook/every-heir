import rawEvidence from '../evidence/court.json?raw';
import { parseExactJson } from '../engine/rational';

// The sealed court check's counts, from the committed results (web/scripts/court-evidence.py).
const { sealed } = parseExactJson(rawEvidence) as {
  sealed: { decided_total: bigint; decided_matched: bigint; decided_mismatched: bigint; decided_refused: bigint };
};

export const courtChip = `Sealed court check: ${sealed.decided_matched} of ${sealed.decided_total} court figures matched, `
  + `${sealed.decided_mismatched} wrong, ${sealed.decided_refused} refused`;

import rawEvidence from '../evidence/court.json?raw';
import { courtChipText } from './court-chip-text';

// The sealed court check's counts, from the committed results (web/scripts/court-evidence.py).
export const courtChip = courtChipText(rawEvidence);

// A court family's chip: its own case first, then the sealed counts. The build's prerendered Reed
// page calls courtChipText with the same title, so both say the same words.
const chips = new Map<string, string>();
export function courtChipFor(title: string) {
  let chip = chips.get(title);
  if (chip === undefined) chips.set(title, chip = courtChipText(rawEvidence, title));
  return chip;
}

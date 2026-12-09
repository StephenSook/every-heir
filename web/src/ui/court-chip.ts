import rawEvidence from '../evidence/court.json?raw';
import { courtChipText } from './court-chip-text';

// The sealed court check's counts, from the committed results (web/scripts/court-evidence.py).
export const courtChip = courtChipText(rawEvidence);

// A court family's chip: its own case first, then the sealed counts. The build's prerendered Reed
// page calls courtChipText with the same title and set, so both say the same words.
const chips = new Map<string, string>();
export function courtChipFor(title: string, set: string) {
  const key = `${set}\n${title}`;
  let chip = chips.get(key);
  if (chip === undefined) chips.set(key, chip = courtChipText(rawEvidence, { title, set }));
  return chip;
}

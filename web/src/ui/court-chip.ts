import rawEvidence from '../evidence/court.json?raw';
import { courtChipText } from './court-chip-text';

// The sealed court check's counts, from the committed results (web/scripts/court-evidence.py).
export const courtChip = courtChipText(rawEvidence);

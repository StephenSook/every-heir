import { readFileSync } from 'node:fs';
import { expect, test } from 'vitest';
import { courtChip } from './court-chip';

test("the court chip says the sealed check's own counts", () => {
  const evidence = JSON.parse(readFileSync(new URL('../evidence/court.json', import.meta.url), 'utf8')) as {
    sealed: { decided_total: number; decided_matched: number; decided_mismatched: number; decided_refused: number };
  };
  const { decided_total: total, decided_matched: matched, decided_mismatched: wrong, decided_refused: refused } = evidence.sealed;
  expect(matched + wrong + refused).toBe(total);
  expect(courtChip).toBe(`Sealed court check: ${matched} of ${total} court figures matched, ${wrong} wrong, ${refused} refused`);
});

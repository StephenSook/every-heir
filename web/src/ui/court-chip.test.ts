import { readFileSync } from 'node:fs';
import { expect, test } from 'vitest';
import { courtChip } from './court-chip';

test("the court chip says the sealed check's own counts, wrong first", () => {
  const evidence = JSON.parse(readFileSync(new URL('../evidence/court.json', import.meta.url), 'utf8')) as {
    sealed: { decided_total: number; decided_matched: number; decided_mismatched: number; decided_refused: number };
  };
  const { decided_total: total, decided_matched: matched, decided_mismatched: wrong, decided_refused: refused } = evidence.sealed;
  expect(matched + wrong + refused).toBe(total);
  expect(courtChip).toBe(`Court check: ${wrong} wrong, ${matched} matched, ${refused} refused with a reason`);
});

// The fact sheet (facts/FACTS.json) is what the README and the film quote: the chip must agree.
test('the court chip agrees with the fact sheet', () => {
  const { facts } = JSON.parse(readFileSync(new URL('../../../facts/FACTS.json', import.meta.url), 'utf8')) as {
    facts: Record<string, { value: number }>;
  };
  const count = (key: string) => facts[`court.sealed.${key}`].value;
  expect(count('matched') + count('mismatched') + count('refused')).toBe(count('figures'));
  expect(courtChip).toBe(`Court check: ${count('mismatched')} wrong, ${count('matched')} matched, ${count('refused')} refused with a reason`);
});

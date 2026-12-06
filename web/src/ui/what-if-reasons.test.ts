import { expect, test } from 'vitest';
import { openReasons } from './what-if-reasons';

const law = { sentence: 'If the wife elects to take Her dower, she has no farther interest in the realty.', cite: 'Code of 1863 § 2452(3)', url: 'https://example.test/1863' };
const names = new Map([['a', 'A'], ['b', 'B'], ['c', 'C']]);

test('each open reason carries its law where one rule decides it, and none otherwise', () => {
  const reasons = openReasons(['a', 'b', 'c'], [
    { person: 'a', codes: ['spouse_not_covered', 'election_unknown'], laws: [null, law] },
    { person: 'b', codes: ['survivorship_unclear'] },
  ], names);
  expect(reasons.map(({ key, law }) => [key, law?.cite ?? null])).toEqual([
    ['a/spouse_not_covered', null], ['a/election_unknown', law.cite], ['b/survivorship_unclear', null], ['c', null],
  ]);
  expect(reasons.at(-1)!.text).toBe("The court record does not work out C's estate.");
});

test('a code listed twice takes the law at whichever index has it', () => {
  const [reason] = openReasons(['a'], [{ person: 'a', codes: ['election_unknown', 'election_unknown'], laws: [null, law] }], names);
  expect(reason.law).toEqual(law);
});

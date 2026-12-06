import { expect, test } from 'vitest';
import { deathNotWorkedOut } from './refusal-text';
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

test("a family typed in here is worded as the user's, not the court record's", () => {
  const reasons = openReasons(['a', 'c'], [{ person: 'a', codes: ['no_heirs_in_scope'], laws: [null] }], names, true);
  expect(reasons.map(({ text }) => text)).toEqual([deathNotWorkedOut('A', 'no_heirs_in_scope', true), "C's estate is not worked out."]);
  expect(reasons[0].text).not.toBe(deathNotWorkedOut('A', 'no_heirs_in_scope', false));
});

test("the record's refused death takes the engine's own messages, matched by person and codes", () => {
  const recorded = { as_of: '1950-12-31', death: 'a', codes: ['spouse_not_covered', 'election_unknown'],
    messages: ['this rule era covers widows only; the husband of A is not recorded as one', "the record does not say whether the husband of A took dower or a child's part"],
    fixes: ["Check the spouse's sex in the record.", "Add the husband's election if the record states it."],
    owners: 1n, of_owners: 1n, holds: [], waiting: [], lines: [] };
  const stopped = [{ person: 'a', codes: ['spouse_not_covered', 'election_unknown'] }, { person: 'b', codes: ['election_unknown'] }];
  const [first, second, other] = openReasons(['a', 'b'], stopped, names, false, recorded);
  expect(first.text).toBe("A's death is not worked out: this rule era covers widows only; the husband of A is not recorded as one.");
  expect(second.text).toBe("A's death is not worked out: the record does not say whether the husband of A took dower or a child's part.");
  // Another death keeps the catalogue's sentence, as does the same death stopped on other codes.
  expect(other.text).toBe(deathNotWorkedOut('B', 'election_unknown', false));
  const [changed] = openReasons(['a'], [{ person: 'a', codes: ['election_unknown'] }], names, false, recorded);
  expect(changed.text).toBe(deathNotWorkedOut('A', 'election_unknown', false));
});

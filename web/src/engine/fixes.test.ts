import { expect, test } from 'vitest';
import refusalText from '../../../docs/refusals.json';
import { fixesFor } from './settle';

// to_settle.fixes, case by case. The vectors carry the husband's case (Jones's 1950 death, random.json)
// and the covered widow's (Brittain), but no spouse without a recorded sex under a widow-only rule, so
// that branch is pinned here from to_settle.py's own sentences.
const catalogue = new Map(refusalText.refusals.map(({ code, fix }) => [code, fix]));
const notCovered = ['spouse_not_covered', 'election_unknown'];

test('an unknown election asks for the covered spouse\'s election, by role', () => {
  expect(fixesFor(['election_unknown'], ['F'])).toEqual(["Add the widow's election if the record states it."]);
  expect(fixesFor(['election_unknown'], ['M'])).toEqual(["Add the husband's election if the record states it."]);
  expect(fixesFor(['election_unknown'], [null])).toEqual(["Add the spouse's election if the record states it."]);
  // Two surviving spouses name no one role.
  expect(fixesFor(['election_unknown'], ['F', 'F'])).toEqual(["Add the spouse's election if the record states it."]);
});

test('where the rule does not cover the spouse, the fix never asks for an election it can\'t use', () => {
  const sexCheck = catalogue.get('spouse_not_covered');
  expect(sexCheck).toBeTruthy();
  expect(fixesFor(notCovered, ['M'])).toEqual(
    [sexCheck, "No election applies under this rule era, so adding one won't settle this death."]);
  // A spouse with no recorded sex may be a widow, so her election is asked for only on that condition.
  expect(fixesFor(notCovered, [null])).toEqual(
    [sexCheck, 'If the record shows the spouse is a widow, add her election too if it states it.']);
  expect(fixesFor(notCovered, [])).toEqual(
    [sexCheck, 'If the record shows the spouse is a widow, add her election too if it states it.']);
  for (const sexes of [['M'], [null], []]) {
    expect(fixesFor(notCovered, sexes).some((fix) => fix.includes('election if the record states it'))).toBe(false);
  }
});

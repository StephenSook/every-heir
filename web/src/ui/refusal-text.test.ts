import { expect, test } from 'vitest';
import refusalText from '../../../docs/refusals.json';
import { deathNotWorkedOut, deathOf, deathRefusalFix, deathRefusalReason, nextStepText, refusalCopy } from './refusal-text';

test('as_of_unclear reads its catalogue row, which holds the wording agreed for all three clients', () => {
  const row = refusalText.refusals.find(({ code }) => code === 'as_of_unclear')!;
  expect(refusalCopy('as_of_unclear')).toEqual({ reason: row.reason, fix: row.fix });
  expect(refusalCopy('as_of_unclear')).toEqual({
    reason: 'The record gives a range for when a person who held a share died. It does not show whether the share had passed by the date you asked about.',
    fix: 'Ask about a date before the range or from its last day onward.',
  });
});

test('a catalogued code reads from docs/refusals.json, and typed-in families get their own no-heirs line', () => {
  const noHeirs = refusalText.refusals.find(({ code }) => code === 'no_heirs_in_scope')!;
  expect(refusalCopy('no_heirs_in_scope')).toEqual({ reason: noHeirs.reason, fix: noHeirs.fix });
  expect(deathRefusalReason('no_heirs_in_scope', false)).toBe(noHeirs.reason);
  expect(deathRefusalReason('no_heirs_in_scope', true))
    .toBe('No spouse or descendant of this person is entered here. Add them to work out this death.');
});

test('a stop card shows the catalogue fix, except where the typed-in line already says what to add', () => {
  const election = refusalText.refusals.find(({ code }) => code === 'election_unknown')!;
  expect(deathRefusalFix('election_unknown', false)).toBe(election.fix);
  expect(deathRefusalFix('election_unknown', true)).toBe(election.fix);
  const noHeirs = refusalText.refusals.find(({ code }) => code === 'no_heirs_in_scope')!;
  expect(deathRefusalFix('no_heirs_in_scope', false)).toBe(noHeirs.fix);
  expect(deathRefusalFix('no_heirs_in_scope', true)).toBeUndefined();
  expect(deathRefusalFix('not_a_code', false)).toBeUndefined();
});

test('a typed-in death stopped only for want of entered heirs reads as a next step; a real refusal does not', () => {
  expect(nextStepText('Rachel Norman Reed', ['no_heirs_in_scope'], true))
    .toBe('Next: under the rules here, no one entered is an heir of Rachel Norman Reed who outlived that death, so it is not worked out. If one who did is missing, add them and work out shares again.');
  expect(nextStepText('Rachel Norman Reed', ['no_heirs_in_scope', 'no_heirs_in_scope'], true)).toBeDefined();
  // A court family's no-heirs refusal is a fact about the record, and any other code is a real stop.
  expect(nextStepText('Rachel Norman Reed', ['no_heirs_in_scope'], false)).toBeUndefined();
  expect(nextStepText('Rachel Norman Reed', ['no_heirs_in_scope', 'election_unknown'], true)).toBeUndefined();
  expect(nextStepText('Rachel Norman Reed', ['election_unknown'], true)).toBeUndefined();
  expect(nextStepText('Rachel Norman Reed', [], true)).toBeUndefined();
});

test("a role the record names someone by takes \"the death of\", not a possessive on a parenthesis", () => {
  expect(deathOf('J. W. Davis')).toBe("J. W. Davis's death");
  expect(deathOf('James Payton, Sr.')).toBe("James Payton, Sr.'s death");
  expect(deathOf('a daughter of Mollie Nunnally (the wife who died in 1950)', true))
    .toBe('The death of a daughter of Mollie Nunnally (the wife who died in 1950)');
  expect(deathOf('her husband (stepfather of her children)')).toBe('the death of her husband (stepfather of her children)');
  expect(deathNotWorkedOut('a son of the decedent (appellant)', 'no_death_date', false)).toMatch(/^The death of a son of the decedent \(appellant\) is not worked out: /);
});

import { expect, test } from 'vitest';
import { courtFigureLine, courtFiguresAtDate, type Figure } from './court-families';

test.each([
  { label: "the court's own figure", verdict: 'matched', graph: '1/8', line: 'Court: 1/8, matched' },
  { label: 'claimed by the heirs and upheld', verdict: 'matched', graph: '1/8', line: 'Court: 1/8, matched' },
  { label: 'stated in the facts, not decided', verdict: 'mismatched', graph: '1/6', line: 'Stated in the opinion: 1/8, graph 1/6' },
  { label: 'claimed, not decided', verdict: 'refused', graph: null, line: 'Claimed: 1/8, not worked out' },
] as const)('$label with verdict $verdict', ({ line, ...figure }) => {
  expect(courtFigureLine({ ...figure, court: '1/8', ambiguous: false })).toBe(line);
});

test('a figure whose date the record marks uncertain is stated, never matched', () => {
  expect(courtFigureLine({ label: "the court's own figure", court: '1/6', graph: '1/6', verdict: 'matched', ambiguous: true }))
    .toBe('Stated in the opinion: 1/6');
});

test('an open question has no figure line', () => {
  expect(courtFigureLine({ label: 'left open by the court', court: null, graph: null, verdict: 'left_open', ambiguous: false }))
    .toBeUndefined();
});

test('a court figure shows while no death falls between its date and the land\'s', () => {
  const figure: Figure = {
    label: "the court's own figure", owners: ['Owner'], owner_ids: ['owner'], tract: 'land',
    as_of: '2000-06-01', ambiguous: false, quote: '', court: '1/8', graph: '1/8', verdict: 'matched', codes: [],
    equal_split: '1/8', equal_split_verdict: 'matched',
  };
  // A death on 1999-03-01, and one some day in 2001.
  const people = [{ died_from: '1999-03-01', died_to: '1999-03-01' }, { died_from: '2001-01-01', died_to: '2001-12-31' },
    { died_from: null, died_to: null }];
  const at = (date: string) => courtFiguresAtDate([figure, { ...figure, as_of: null }], date, people);
  // Reed's case: the land's last death comes before the opinion, so the figure shows on that date.
  expect(at('1999-03-01')).toEqual([figure]);
  expect(at('2000-06-01')).toEqual([figure]);
  expect(at('2000-12-31')).toEqual([figure]);
  // A death between the two dates changes the shares.
  expect(at('1999-02-28')).toEqual([]);
  // Any day of a death's range counts.
  expect(at('2001-01-01')).toEqual([]);
  expect(at('2002-01-01')).toEqual([]);
});

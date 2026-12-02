import { expect, test } from 'vitest';
import { layoutLandBar } from './land-layout';
import type { Holding } from '../engine/verify';

// Test fixture: a tract with simple fractions and one extra-large denominator.
function holding(owner: string, num: bigint, den: bigint): Holding {
  return { tract: 'test', owner, num, den, paths: 1n, died_unsettled: false };
}

test('widths_are_exact_proportions', () => {
  const rows = [holding('first', 1n, 3n), holding('second', 1n, 2n), holding('third', 1n, 6n)];
  const { denominator, segments } = layoutLandBar(rows, 600);
  expect(segments.map(({ weight }) => weight)).toEqual([2n, 3n, 1n]);
  expect(segments.reduce((sum, { weight }) => sum + weight, 0n)).toBe(denominator);
  segments.forEach(({ weight }, index) => expect(weight * rows[index].den).toBe(denominator * rows[index].num));
});

test('tail_folds_under_3px', () => {
  const rows = [holding('large', 994n, 1000n), holding('at-cutoff', 3n, 1000n),
    holding('under-cutoff', 2n, 1000n), holding('smallest', 1n, 1000n)];
  const { segments } = layoutLandBar(rows, 1000);
  const tail = segments.find((segment) => segment.kind === 'tail');
  expect(segments.map(({ kind, weight }) => [kind, weight])).toEqual([
    ['owner', 994n], ['owner', 3n], ['tail', 3n],
  ]);
  expect(tail?.members.map(({ row }) => row.owner)).toEqual(['under-cutoff', 'smallest']);
  expect(layoutLandBar(rows, 3000).segments.find(({ kind }) => kind === 'tail')).toBeUndefined();
});

test('unrecorded_land_and_a_19_digit_fraction_keep_their_widths', () => {
  const den = 9223372036854775807n;
  const { denominator, segments } = layoutLandBar([holding('tiny', 1n, den)], 1000);
  expect(denominator).toBe(den);
  expect(segments.map(({ kind, weight }) => [kind, weight])).toEqual([['tail', 1n], ['unrecorded', den - 1n]]);
});

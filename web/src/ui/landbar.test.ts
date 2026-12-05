import { readFileSync } from 'node:fs';
import { expect, test } from 'vitest';
import { layoutLandBar, orderLandRows, planLandLabels } from './land-layout';
import { expectedHoldings, parseExport } from '../engine/verify';
import type { Holding } from '../engine/verify';

// Test fixture: a tract with simple fractions and one extra-large denominator.
function holding(owner: string, num: bigint, den: bigint): Holding {
  return { tract: 'test', owner, num, den, paths: 1n, died_unsettled: false };
}

const measureLabel = (text: string) => text.length * 7.2;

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

test('land_bar_labels_fold_equal_small_shares', () => {
  const reed = parseExport(readFileSync(new URL('../../../data/export/reed-v-norman.json', import.meta.url), 'utf8'));
  const rows = orderLandRows(expectedHoldings(reed, '1920-12-31'));
  const names = new Map(reed.facts.people.map(({ id, name }) => [id, name]));

  expect(planLandLabels).toBeTypeOf('function');
  for (const width of [1392, 342]) {
    const land = layoutLandBar(rows, width);
    const labels = planLandLabels(land, names, width, measureLabel);
    expect(labels.find(({ owners }) => owners.includes('jc-reed'))?.text, `${width}px`).toBe('J. C. Reed 5/8');
    const small = rows.filter(({ num, den }) => num === 1n && den === 40n).map(({ owner }) => owner);
    const folded = labels.filter(({ owners }) => owners.some((owner) => small.includes(owner)));
    expect(folded.map(({ text, owners }) => ({ text, owners })), `${width}px`).toEqual([
      { text: '5 × 1/40', owners: small },
    ]);
    expect(labels.flatMap(({ owners }) => owners)).toEqual(rows.map(({ owner }) => owner));
    for (const [i, label] of labels.entries()) {
      expect(label.left).toBeGreaterThanOrEqual(labels[i - 1]?.right ?? 0);
      expect(label.right).toBeLessThanOrEqual(width);
      expect(label.right - label.left).toBeGreaterThanOrEqual(measureLabel(label.text));
    }
  }
});

test('a_narrow_run_includes_every_member_of_the_tail', () => {
  const rows = [holding('large', 994n, 1000n), holding('edge', 3n, 1000n),
    holding('tiny', 2n, 1000n), holding('smallest', 1n, 1000n)];
  const width = 1000;
  const labels = planLandLabels(layoutLandBar(rows, width), new Map(), width, measureLabel);
  expect(labels.map(({ text }) => text)).toEqual(['large 994/1000', '3 small shares']);
  expect(labels[1]).toMatchObject({ owners: ['edge', 'tiny', 'smallest'], start: 994, end: width });
  expect(labels[1].left).toBeGreaterThanOrEqual(labels[0].right);
  expect(labels[1].right).toBeLessThanOrEqual(width);
});

test("every label carries its owners' full names and shares, also where the bar shows only the share", () => {
  const reed = parseExport(readFileSync(new URL('../../../data/export/reed-v-norman.json', import.meta.url), 'utf8'));
  const rows = orderLandRows(expectedHoldings(reed, '1920-12-31'));
  const names = new Map(reed.facts.people.map(({ id, name }) => [id, name]));
  const share = new Map(rows.map(({ owner, num, den }) => [owner, `${num}/${den}`]));
  for (const width of [1392, 342]) {
    const labels = planLandLabels(layoutLandBar(rows, width), names, width, measureLabel);
    for (const { owners, full } of labels) {
      expect(full, `${width}px`).toBe(owners.map((owner) => `${names.get(owner)} ${share.get(owner)}`).join(', '));
    }
  }
  // On a desktop the 1/8 shares are too narrow for their owners' names, so the bar shows the share alone.
  const desktop = planLandLabels(layoutLandBar(rows, 1392), names, 1392, measureLabel);
  expect(desktop.some(({ text, full, folded }) => !folded && /^\d+\/\d+$/.test(text) && full.endsWith(` ${text}`) && full !== text)).toBe(true);
});

test('a new heir too narrow for a name says New before the share, and a neighbour of the same share does not', () => {
  const rows = [holding('first', 8n, 10n), holding('late-heir', 1n, 10n), holding('neighbour', 1n, 10n)];
  const width = 900;
  const names = new Map([['first', 'First owner'], ['late-heir', 'Late heir (example)'], ['neighbour', 'A neighbouring owner']]);
  const labels = planLandLabels(layoutLandBar(rows, width), names, width, measureLabel, 'late-heir');
  expect(labels.map(({ owners, text }) => [owners[0], text])).toEqual([
    ['first', 'First owner 8/10'], ['late-heir', 'New 1/10'], ['neighbour', '1/10'],
  ]);
  // Where "New 1/10" does not fit but the share does, the new heir's piece says "New".
  const narrow = 420;
  const tight = planLandLabels(layoutLandBar(rows, narrow), names, narrow, measureLabel, 'late-heir');
  const piece = tight.find(({ owners }) => owners[0] === 'late-heir');
  expect(piece).toMatchObject({ text: 'New', folded: false });
  expect(tight.find(({ owners }) => owners[0] === 'neighbour')?.text).toBe('1/10');
  // Without a new heir, both read as the share alone.
  expect(planLandLabels(layoutLandBar(rows, width), names, width, measureLabel).map(({ text }) => text))
    .toEqual(['First owner 8/10', '1/10', '1/10']);
});

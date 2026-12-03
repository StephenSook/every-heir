import { expect, test } from 'vitest';
import refusalText from '../../../docs/refusals.json';
import { groupRefusals, refusalGroups } from './refusal-catalog';

test('groups the catalogue rows by when in display order', () => {
  const expected = ['phone_store', 'entry', 'settle', 'holdings', 'court_check', 'model_tool'].map((when) => ({
    when,
    rows: refusalText.refusals.filter((row) => row.when.includes(when)),
  }));

  expect(refusalGroups.map(({ when, rows }) => ({ when, rows }))).toEqual(expected);
});

test('includes a refusal in every group it names', () => {
  const [row] = refusalText.refusals;
  const shared = { ...row, when: ['entry', 'settle'] };

  expect(groupRefusals([shared]).map(({ rows }) => rows)).toEqual([[], [shared], [shared], [], [], []]);
});

test('rejects an unknown group even when the row has a known group', () => {
  const [row] = refusalText.refusals;

  expect(() => groupRefusals([{ ...row, when: [...row.when, 'unknown_group'] }]))
    .toThrow('unknown_group');
});

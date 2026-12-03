import { expect, test, vi } from 'vitest';

// A catalogue without the as_of_unclear row: the page must not fall back to text of its own.
vi.mock('../../../docs/refusals.json', () => ({
  default: { refusals: [{ code: 'no_heirs_in_scope', when: ['settle'], reason: 'r', fix: 'f' }] },
}));

test('a code missing from docs/refusals.json has no reason or fix on the page', async () => {
  const { refusalCopy } = await import('./refusal-text');
  expect(refusalCopy('as_of_unclear')).toBeUndefined();
  expect(refusalCopy('no_heirs_in_scope')).toEqual({ reason: 'r', fix: 'f' });
});

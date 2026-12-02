import { expect, test } from 'vitest';
import { measureEdit } from '../fixtures/measure-edit';

test('the median warm 60-person edit meets the 100 ms laptop budget', async () => {
  const median = await measureEdit();
  expect(median).toBeGreaterThan(0);
  expect(median).toBeLessThanOrEqual(100);
}, 15000);

import { expect, test } from 'vitest';
import { ownerButtonLabel } from './owner-button-label';

test('the spoken name holds the visible name and share, in order', () => {
  expect(ownerButtonLabel('J. C. Reed', 5n, 8n, 2n, false)).toBe('J. C. Reed, 5/8, 2 lines of descent');
  expect(ownerButtonLabel('J. B. Norman', 1n, 8n, 1n, false)).toBe('J. B. Norman, 1/8, 1 line of descent');
});

test('an owner whose estate is not worked out says so where the button shows it', () => {
  expect(ownerButtonLabel('Mary A. Carter', 1n, 1n, 1n, true)).toBe('Mary A. Carter, estate not worked out, 1/1, 1 line of descent');
});

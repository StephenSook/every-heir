import { expect, test } from 'vitest';
import { pageTitle } from './router';

test('each view names its tab', () => {
  expect(pageTitle('/check')).toBe('Court check · Every Heir');
  expect(pageTitle('/judge')).toBe('For judges · Every Heir');
  expect(pageTitle('/worksheet')).toBe('Worksheet · Every Heir');
  // A view's own name wins over the land's.
  expect(pageTitle('/worksheet', 'Reed v. Norman (Ga. 1924)')).toBe('Worksheet · Every Heir');
  expect(pageTitle('/', 'Reed v. Norman (Ga. 1924)')).toBe('Reed v. Norman (Ga. 1924) · Every Heir');
  expect(pageTitle('/')).toBe('Every Heir');
});

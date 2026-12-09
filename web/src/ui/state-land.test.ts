import { readFileSync } from 'node:fs';
import { expect, test } from 'vitest';

test('owner headings let exact fractions wrap on narrow screens', () => {
  const css = readFileSync(new URL('./state-land.css', import.meta.url), 'utf8');
  expect(css).toMatch(/\.state-land\s*\{[^}]*overflow-wrap:\s*anywhere\s*;/);
  expect(css).toMatch(/\.state-tract h3 strong\s*\{[^}]*white-space:\s*normal\s*;/);
});

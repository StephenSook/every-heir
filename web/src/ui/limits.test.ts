import { readFileSync } from 'node:fs';
import { expect, test } from 'vitest';
import { shareLimit, worksheetLimit } from './limits';

const scope = 'Georgia, Florida, New York, North Carolina, South Carolina, Texas, Virginia and Alabama only.';

test('a Georgia share and its worksheet say Georgia law only', () => {
  expect(shareLimit).toBe('Georgia law only. Not legal advice.');
  expect(worksheetLimit).toBe('Georgia law only. A worksheet to bring to a lawyer. Not legal advice.');
});

test('the static footer lists all eight states', () => {
  const html = readFileSync(new URL('../../index.html', import.meta.url), 'utf8');
  expect(html).toContain(`<footer>${scope} Not legal advice.</footer>`);
});

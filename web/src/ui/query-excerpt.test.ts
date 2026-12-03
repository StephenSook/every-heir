import { readFileSync } from 'node:fs';
import { expect, test } from 'vitest';
import { holdingsMatchExcerpt } from './query-excerpt';

test('preserves the MATCH lines up to the first WITH in holdings.cypher', () => {
  const source = readFileSync(new URL('../../../cypher/holdings.cypher', import.meta.url), 'utf8');
  const lines = source.split('\n');
  const start = lines.findIndex((line) => line.startsWith('MATCH '));
  const end = lines.findIndex((line, index) => index > start && line.startsWith('WITH '));

  expect(start).toBeGreaterThanOrEqual(0);
  expect(end).toBeGreaterThan(start);
  expect(holdingsMatchExcerpt(source)).toBe(lines.slice(start, end).join('\n'));
});

test('finds moved clauses and preserves indentation and line endings', () => {
  const match = 'MATCH (p)\r\nWHERE p.active\r\n  AND p.ready  ';
  const source = `// MATCH and WITH are keywords\r\n\r\n${match}\r\nWITH p\r\nMATCH (q)\r\nWITH q`;

  expect(holdingsMatchExcerpt(source)).toBe(match);
});

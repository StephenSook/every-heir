import { fileURLToPath } from 'node:url';
import { expect, test } from 'vitest';
import config from '../vite.config.ts';

test('allows the court export directory and the existing dev server paths', () => {
  const { server } = config({ command: 'serve', mode: 'development' });
  const allow = server?.fs?.allow;
  expect(allow).toContain(fileURLToPath(new URL('../../data/export/', import.meta.url)));
  expect(allow).toEqual(expect.arrayContaining([
    '../',
    '../../cypher/',
    '../../docs/refusals.json',
    '../../data/MANIFEST.sha256',
    '../../rules/georgia.json',
    '../../sources/manifest.json',
  ].map((path) => fileURLToPath(new URL(path, import.meta.url)))));
});

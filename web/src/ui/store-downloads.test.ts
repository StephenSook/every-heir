import { createHash } from 'node:crypto';
import { readFileSync } from 'node:fs';
import { expect, test } from 'vitest';
import store from '../evidence/store.json';
import { downloads } from './download-paths';

const repo = new URL('../../../', import.meta.url);
const pins = new Map(readFileSync(new URL('data/MANIFEST.sha256', repo), 'utf8').trimEnd().split('\n').map((line) => {
  const [hash, path] = line.split('  ');
  return [path, hash] as const;
}));

test('the store hash the check page shows is the one the manifest pins', () => {
  const bytes = readFileSync(new URL('data/every-heir.rl', repo));
  expect(store.sha256).toBe(pins.get('data/every-heir.rl'));
  expect(createHash('sha256').update(bytes).digest('hex')).toBe(store.sha256);
});

test('each download is a committed file served under downloads/ by its own name', () => {
  expect(downloads.map(({ from }) => from)).toEqual(['data/every-heir.rl', 'cypher/holdings.cypher']);
  for (const { from, to } of downloads) {
    expect(readFileSync(new URL(from, repo)).length).toBeGreaterThan(0);
    expect(to).toBe(`downloads/${from.split('/').pop()}`);
  }
});

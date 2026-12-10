import { readFileSync } from 'node:fs';
import { expect, test } from 'vitest';

const map = JSON.parse(readFileSync(new URL('../../public/us-states.json', import.meta.url), 'utf8'));

test('the map file and the licenses page carry the us-atlas ISC notice word for word', () => {
  expect(map.source.license).toBe('ISC');
  const notice: string = map.source.notice;
  expect(notice.startsWith('Copyright 2013-2019 Michael Bostock\n')).toBe(true);
  expect(notice).toContain('Permission to use, copy, modify, and/or distribute this software for any purpose');
  expect(notice).toContain('THIS SOFTWARE.');
  const licenses = readFileSync(new URL('../../../docs/licenses.md', import.meta.url), 'utf8');
  expect(licenses).toContain(notice);
  expect(licenses).toMatch(/^\| `us-atlas` [^|]*\| 3\.0\.1 \| ISC \|/m);
  expect(licenses).toContain('U.S. Census Bureau');
});

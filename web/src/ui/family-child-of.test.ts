import { readFileSync } from 'node:fs';
import { expect, test } from 'vitest';
import { parseExport } from '../engine/verify';
import { childOfLines } from './FamilyCards';

const reed = parseExport(readFileSync(new URL('../../../data/export/reed-v-norman.json', import.meta.url), 'utf8'));

test("each child's card names its recorded parents in the record's order, and no one else gets a line", () => {
  const lines = childOfLines(reed.facts);
  expect(lines.get('jc-reed')).toBe('J. J. Reed and Rachel Norman Reed');
  expect(lines.get('jb-norman')).toBe('Rachel Norman Reed');
  expect(lines.get('grandchild-1')).toBe('Elizabeth Norman Reed');
  // The first holder and his wife have no recorded parents.
  expect(lines.has('jj-reed')).toBe(false);
  expect(lines.has('rachel-norman-reed')).toBe(false);
  expect([...lines.keys()].sort()).toEqual([...new Set(reed.facts.child_of.map(({ child }) => child))].sort());
});

test('a parent recorded twice is named once, and three parents read as a list', () => {
  const people = [{ id: 'c', name: 'Child' }, { id: 'a', name: 'A' }, { id: 'b', name: 'B' }, { id: 'd', name: 'D' }];
  const child_of = [{ child: 'c', parent: 'a' }, { child: 'c', parent: 'a' }, { child: 'c', parent: 'b' }];
  expect(childOfLines({ people, child_of } as never).get('c')).toBe('A and B');
  expect(childOfLines({ people, child_of: [...child_of, { child: 'c', parent: 'd' }] } as never).get('c')).toBe('A, B, and D');
});

import { readFileSync } from 'node:fs';
import { expect, test } from 'vitest';
import { parseExport } from '../engine/verify';
import { stoppedHoldingText } from './answer';

test('a stopped bar names the holder from the court record without a fraction', () => {
  const { facts } = parseExport(readFileSync(new URL('../../../data/export/bell-v-carter.json', import.meta.url), 'utf8'));
  const rows = facts.held.map(({ person }) => ({ owner: person }));
  const names = new Map(facts.people.map(({ id, name }) => [id, name]));
  expect(stoppedHoldingText([...rows, ...rows], names)).toBe('Mary A. Carter held the land. The split is not worked out.');
  expect(stoppedHoldingText([], names)).toBe('The split is not worked out.');
});

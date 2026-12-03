import { readFileSync } from 'node:fs';
import { expect, test } from 'vitest';
import { parseExport } from '../engine/verify';
import { longestAsOfNote } from './Land';

const exports = new URL('../../../data/export/', import.meta.url);

test.each([
  ['reed-v-norman', 'Death date uncertain for J. J. Reed.'],
  ['gigger-v-white', 'Death date uncertain for the decedent (mother of the appellants).'],
  ['hughes-v-heard', ''],
])('sizes the date note for %s', (id, sentence) => {
  const { facts, deaths } = parseExport(readFileSync(new URL(`${id}.json`, exports), 'utf8'));
  expect(longestAsOfNote(facts, deaths)).toBe(sentence);
});

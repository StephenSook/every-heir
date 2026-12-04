import { readFileSync } from 'node:fs';
import { expect, test } from 'vitest';
import { askPresets, personLink, presetNotes, queryParameters } from './AskGraph';

test('the nine presets use the README table questions and their Cypher file names', () => {
  const readme = readFileSync(new URL('../../../README.md', import.meta.url), 'utf8');
  const section = readme.split('### Questions the graph answers')[1].split('\n### ')[0];
  expect(askPresets.map(({ file }) => file)).toEqual([
    'holdings.cypher', 'holdings_unclear.cypher', 'descendants.cypher', 'spouses.cypher', 'sum_shares.cypher',
    'deaths.cypher', 'election_eras.cypher', 'tract_holders.cypher', 'engine_version.cypher',
  ]);
  for (const { question, file } of askPresets) {
    const row = section.split('\n').find((line) => line.endsWith(`](cypher/${file}) |`));
    expect(row?.split(' | ')[0]).toBe(`| ${question}`);
  }
});

test('fields come from the query parameters and skip comments and quoted text', () => {
  expect(queryParameters("// $comment\nRETURN '$literal', /* $note */ $tract, $as_of, $tract, $unknown AS `$label`"))
    .toEqual(['tract', 'as_of', 'unknown']);
});

test('each preset note belongs to a preset', () => {
  const files = new Set(askPresets.map(({ file }) => file));
  expect(Object.keys(presetNotes).length).toBeGreaterThan(0);
  for (const file of Object.keys(presetNotes)) expect(files.has(file), file).toBe(true);
});

test("a person link opens that person's paths on the query's date, and leaves out a date that isn't one", () => {
  expect(personLink('jc-reed', '1919-12-31')).toBe('#/owner/jc-reed?asof=1919-12-31');
  expect(personLink('a b/c', '1919-12-31')).toBe('#/owner/a%20b%2Fc?asof=1919-12-31');
  expect(personLink('jc-reed', '1919-12-31T00:00')).toBe('#/owner/jc-reed');
  expect(personLink('jc-reed', undefined)).toBe('#/owner/jc-reed');
});

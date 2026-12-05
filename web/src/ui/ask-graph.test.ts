import { readFileSync } from 'node:fs';
import { expect, test } from 'vitest';
import { askPresets, linkDate, personLink, presetNotes, queryParameters, splitQuery } from './AskGraph';

test('the nine presets use the README table questions and their Cypher file names', () => {
  const engine = readFileSync(new URL('../../../docs/engine.md', import.meta.url), 'utf8');
  const section = engine.split('## Questions the graph answers')[1].split('\n## ')[0];
  expect(askPresets.map(({ file }) => file)).toEqual([
    'holdings.cypher', 'holdings_unclear.cypher', 'descendants.cypher', 'spouses.cypher', 'sum_shares.cypher',
    'deaths.cypher', 'election_eras.cypher', 'tract_holders.cypher', 'engine_version.cypher',
  ]);
  for (const { question, file } of askPresets) {
    const row = section.split('\n').find((line) => line.endsWith(`](../cypher/${file}) |`));
    expect(row?.split(' | ')[0]).toBe(`| ${question}`);
  }
});

test('fields come from the query parameters and skip comments and quoted text', () => {
  expect(queryParameters("// $comment\nRETURN '$literal', /* $note */ $tract, $as_of, $tract, $unknown AS `$label`"))
    .toEqual(['tract', 'as_of', 'unknown']);
});

test('each preset shows its query from the first line of Cypher, with the comments kept for About', () => {
  for (const { file } of askPresets) {
    const statement = readFileSync(new URL(`../../../cypher/${file}`, import.meta.url), 'utf8');
    const { about, query } = splitQuery(statement);
    expect(query.trimStart(), file).toBe(query);
    expect(query.startsWith('//'), file).toBe(false);
    expect(statement.endsWith(query), file).toBe(true);
    expect(about.length, file).toBeGreaterThan(0);
    expect(queryParameters(query), file).toEqual(queryParameters(statement));
  }
  expect(splitQuery('// one\n//two\n\nMATCH (n)\n// inside\nRETURN n')).toEqual({ about: 'one two', query: 'MATCH (n)\n// inside\nRETURN n' });
  expect(splitQuery('// only a comment')).toEqual({ about: '', query: '// only a comment' });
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

test("a person link names the family unless it is Reed's, the one the page opens on", () => {
  expect(personLink('roach-child-1', '1998-09-13', 'roach-v-roach')).toBe('#/owner/roach-child-1?family=roach-v-roach&asof=1998-09-13');
  expect(personLink('roach-child-1', undefined, 'roach-v-roach')).toBe('#/owner/roach-child-1?family=roach-v-roach');
  expect(personLink('jc-reed', '1919-12-31', undefined)).toBe('#/owner/jc-reed?asof=1919-12-31');
});

test("a link opens the land on the query's date, or on the land's last date when the query read a later one", () => {
  const years = { first: 1898, last: 1921 };
  expect(linkDate('1919-12-31', years)).toBe('1919-12-31');
  expect(linkDate('2026-12-31', years)).toBe('1921-12-31');
  expect(linkDate('1850-01-01', years)).toBeUndefined();
  // The slider's first stop opens, though it falls before the first year.
  expect(linkDate('1897-12-31', { ...years, start: '1897-12-31' })).toBe('1897-12-31');
  expect(linkDate('1897-12-30', { ...years, start: '1897-12-31' })).toBeUndefined();
  // A family with no recorded death has one land and no dates to open on.
  expect(linkDate('1909-06-01', null)).toBeUndefined();
  // Not a real calendar date, so the land would ignore it.
  expect(linkDate('1919-02-31', years)).toBeUndefined();
  expect(personLink('jc-reed', '2026-12-31', undefined, years)).toBe('#/owner/jc-reed?asof=1921-12-31');
  expect(personLink('mary-a-carter', '1909-06-01', 'bell-v-carter', null)).toBe('#/owner/mary-a-carter?family=bell-v-carter');
});

import { readFileSync } from 'node:fs';
import { expect, test } from 'vitest';
import { opinionPage } from './court-families';

// The court check links each opinion to its readable page, not the JSON file the evidence names.
test('each court opinion opens as the readable page beside its JSON file', () => {
  const { cases } = JSON.parse(readFileSync(new URL('../evidence/court.json', import.meta.url), 'utf8')) as {
    cases: { url: string }[];
  };
  expect(cases).toHaveLength(9);
  for (const { url } of cases) {
    const match = /^https:\/\/static\.case\.law\/(.+)\/cases\/([^/]+)\.json$/.exec(url);
    expect(match, url).not.toBeNull();
    expect(opinionPage(url)).toBe(`https://static.case.law/${match![1]}/html/${match![2]}.html`);
  }
  expect(opinionPage('https://static.case.law/ga/157/cases/0183-01.json')).toBe('https://static.case.law/ga/157/html/0183-01.html');
});

test('an address of any other shape is kept as it is', () => {
  for (const url of [
    'https://static.case.law/ga/157/html/0183-01.html',
    'https://example.org/ga/157/cases/0183-01.json',
    'https://static.case.law/ga/157/cases/0183-01.json?download=1',
  ]) expect(opinionPage(url)).toBe(url);
});

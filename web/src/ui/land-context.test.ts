import { readFileSync } from 'node:fs';
import { expect, test } from 'vitest';
import { expectedHoldings, parseExport } from '../engine/verify';
import { dateText } from './answer';
import { landContext } from './land-context';

function readFamily(id: string) {
  return parseExport(readFileSync(new URL(`../../../data/export/${id}.json`, import.meta.url), 'utf8'));
}

test.each([
  ['bell-v-carter', 'Mary A. Carter died in 1909.'],
  ['brittain-bros-v-davis', 'J. W. Davis died on February 24, 1920.'],
  ['frady-v-irvin', 'The decedent (co-owner of the Bertie Green Place) and his widow held the land.'],
  ['gigger-v-white', 'The decedent (mother of the appellants) died in 1988.'],
  ['hughes-v-heard', 'Tiskie Lindsey died on October 25, 1936.'],
  ['jones-v-alexander', 'Mollie Nunnally died in 1924 with no will.'],
  ['payton-v-johnson', 'James Payton, Sr. died in 1941 with no will.'],
  ['reed-v-norman', 'J. J. Reed died in 1898 or 1899 with no will.'],
  ['roach-v-roach', 'A son of Joseph S. Roach, Sr. (the 1998 decedent) died on September 13, 1998.'],
])('describes the land in %s', (id, opening) => {
  const family = readFamily(id);
  const asof = Object.keys(family.expected).sort().at(-1);
  const rows = asof ? expectedHoldings(family, asof) : [];
  const context = landContext(family.facts, { asof, rows, stopped: family.deaths.every(({ settled }) => !settled) });
  expect(context.includes('with no will')).toBe(/intesta/i.test(family.facts.held[0].quote ?? ''));
  expect(context).toBe(asof ? `${opening} On ${dateText(asof)} the land has ${rows.length} owners.` : opening);
});

test('shows only the first holding at the replay start', () => {
  const { facts } = readFamily('reed-v-norman');
  expect(landContext(facts, { asof: '1897-12-31', rows: [], beforeDeaths: true })).toBe('J. J. Reed held the land.');
  expect(landContext(facts, { asof: '1897-12-31', rows: [] })).toBe('J. J. Reed held the land.');
});

test('leaves out the owner count when the date is refused', () => {
  const { facts } = readFamily('reed-v-norman');
  expect(landContext(facts, { asof: '1920-06-01', rows: [], unclear: true }))
    .toBe('J. J. Reed died in 1898 or 1899 with no will.');
});

test('a death range over more than two years reads as between its years', () => {
  const reed = readFamily('reed-v-norman');
  const people = reed.facts.people.map((person) => person.id === 'jj-reed'
    ? { ...person, died_from: '1897-01-01', died_to: '1899-12-31' } : person);
  const rows = expectedHoldings(reed, '1920-12-31');
  expect(landContext({ ...reed.facts, people }, { asof: '1920-12-31', rows }))
    .toMatch(/^J\. J\. Reed died between 1897 and 1899 with no will\./);
});

test("another person's earlier death leaves the first holding as it is", () => {
  const reed = readFamily('reed-v-norman');
  const stranger = { ...reed.facts.people[0], id: 'stranger', name: 'Someone unlinked', died_from: '1890-01-01', died_to: '1890-01-01' };
  const holding = [{ ...expectedHoldings(reed, '1920-12-31')[0], owner: 'jj-reed', num: 1n, den: 1n, paths: 1n }];
  expect(landContext({ ...reed.facts, people: [...reed.facts.people, stranger] }, { asof: '1897-12-30', rows: holding }))
    .toBe('J. J. Reed held the land.');
});

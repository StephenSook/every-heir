import { readFileSync } from 'node:fs';
import { expect, test } from 'vitest';
import { parseExport } from '../engine/verify';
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
])('says what the land page for %s is about', (id, line) => {
  const { facts } = readFamily(id);
  // "with no will" only where the court's own words for the holding say intestate.
  expect(landContext(facts).includes('with no will')).toBe(/intesta/i.test(facts.held[0].quote ?? ''));
  expect(landContext(facts)).toBe(line);
});

test('a death range over more than two years reads as between its years', () => {
  const reed = readFamily('reed-v-norman');
  const people = reed.facts.people.map((person) => person.id === 'jj-reed'
    ? { ...person, died_from: '1897-01-01', died_to: '1899-12-31' } : person);
  expect(landContext({ ...reed.facts, people })).toBe('J. J. Reed died between 1897 and 1899 with no will.');
});

test('a first holder with no recorded death held the land', () => {
  const reed = readFamily('reed-v-norman');
  const people = reed.facts.people.map((person) => person.id === 'jj-reed'
    ? { ...person, died_from: null, died_to: null } : person);
  expect(landContext({ ...reed.facts, people })).toBe('J. J. Reed held the land.');
});

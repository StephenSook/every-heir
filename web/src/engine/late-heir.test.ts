import { readFileSync } from 'node:fs';
import { expect, test } from 'vitest';
import type { FamilyExport } from './export-types';
import { lateHeirChanges, lateHeirId, lateHeirParents } from './late-heir';
import { parseExport } from './verify';

const load = (id: string) => parseExport(readFileSync(new URL(`../../../data/export/${id}.json`, import.meta.url), 'utf8'));
const courts = ['bell-v-carter', 'brittain-bros-v-davis', 'frady-v-irvin', 'gigger-v-white', 'hughes-v-heard',
  'jones-v-alexander', 'payton-v-johnson', 'reed-v-norman', 'roach-v-roach'];

test('a late heir is born a year before the death and alive on the record\'s latest date', () => {
  const reed = load('reed-v-norman');
  // Elizabeth Norman Reed died in 1902 (1902-01-01 to 1902-12-31); J. C. Reed was known alive on 1923-01-27.
  expect(lateHeirChanges(reed.facts, 'elizabeth-norman-reed', 'yes')).toEqual([
    { kind: 'add_person', id: 'late-heir-elizabeth-norman-reed', name: 'Late heir (example)',
      born: ['1901-01-01', '1901-01-01'], alive_on: '1923-01-27' },
    { kind: 'add_child', child: 'late-heir-elizabeth-norman-reed', parent: 'elizabeth-norman-reed', eligible: 'yes' },
  ]);
  // The answer to the eligibility question goes on the link as given.
  expect(lateHeirChanges(reed.facts, 'jj-reed', 'no')?.[1]).toMatchObject({ parent: 'jj-reed', eligible: 'no' });
  // Roach's decedent died on 1998-09-13; the children were known alive on 2004-08-23.
  expect(lateHeirChanges(load('roach-v-roach').facts, 'roach-decedent', 'yes')?.[0])
    .toMatchObject({ born: ['1997-09-13', '1997-09-13'], alive_on: '2004-08-23' });
});

test('there is no late heir for a living person, a born-too-late parent, or twice', () => {
  const facts = structuredClone(load('reed-v-norman').facts);
  expect(lateHeirChanges(facts, 'jc-reed', 'yes')).toBeUndefined();
  expect(lateHeirChanges(facts, 'nobody', 'yes')).toBeUndefined();
  const rachel = facts.people.find(({ id }) => id === 'rachel-norman-reed')!;
  rachel.born_from = rachel.born_to = '1919-06-01';
  expect(lateHeirChanges(facts, 'rachel-norman-reed', 'yes')).toBeUndefined();
  rachel.born_from = rachel.born_to = '1919-01-01';
  expect(lateHeirChanges(facts, 'rachel-norman-reed', 'yes')?.[0]).toMatchObject({ born: ['1919-01-01', '1919-01-01'] });
  facts.people.push({ ...facts.people[0], id: lateHeirId('jj-reed') });
  expect(lateHeirChanges(facts, 'jj-reed', 'yes')).toBeUndefined();
});

test('a leap day moves back to February 28', () => {
  const facts = structuredClone(load('roach-v-roach').facts);
  const decedent = facts.people.find(({ id }) => id === 'roach-decedent')!;
  decedent.died_from = decedent.died_to = '2000-02-29';
  expect(lateHeirChanges(facts, 'roach-decedent', 'yes')?.[0]).toMatchObject({ born: ['1999-02-28', '1999-02-28'] });
});

// Offered on a dead person whose death the replay settled, or who has no recorded outcome and has
// children (a share can pass through them by representation). A death the record refuses stays
// refused under an edit, so a late heir there would change nothing.
test('the cards that offer a late heir', () => {
  const offered = Object.fromEntries(courts.map((id) => {
    const family = load(id);
    const latest = '9999-12-31';
    return [id, [...lateHeirParents(family.facts, family.deaths, latest)].sort()];
  }));
  expect(offered).toEqual({
    'bell-v-carter': [],
    'brittain-bros-v-davis': [],
    'frady-v-irvin': ['frady-decedent'],
    'gigger-v-white': ['gigger-decedent'],
    'hughes-v-heard': [],
    'jones-v-alexander': ['mollie-nunnally'],
    'payton-v-johnson': [],
    'reed-v-norman': ['elizabeth-norman-reed', 'jj-reed', 'rachel-norman-reed'],
    'roach-v-roach': ['roach-decedent'],
  });
});

// After an unrelated edit the replay lists Elizabeth's death with no outcome and no reasons; her
// children still take through her, so her card still offers a late heir.
test('a death left out by an edit replay still offers a late heir through its children', () => {
  const reed = load('reed-v-norman');
  const deaths = [...reed.deaths, { person: 'elizabeth-norman-reed', settled: false, codes: [] }];
  expect([...lateHeirParents(reed.facts, deaths, '1920-12-31')].sort())
    .toEqual(['elizabeth-norman-reed', 'jj-reed', 'rachel-norman-reed']);
  // A death the replay refused, with reasons, does not.
  const refused = [...reed.deaths, { person: 'elizabeth-norman-reed', settled: false, codes: ['survivorship_unclear'] }];
  expect(lateHeirParents(reed.facts, refused, '1920-12-31').has('elizabeth-norman-reed')).toBe(false);
});

test('only people dead on the date shown, and none once a late heir is in the family', () => {
  const reed = load('reed-v-norman');
  expect([...lateHeirParents(reed.facts, reed.deaths, '1900-12-31')]).toEqual(['jj-reed']);
  const facts: FamilyExport['facts'] = structuredClone(reed.facts);
  facts.people.push({ ...facts.people[0], id: lateHeirId('rachel-norman-reed') });
  expect([...lateHeirParents(facts, reed.deaths, '1920-12-31')]).toEqual([]);
  // The top-bar example on Reed counts too.
  facts.people[facts.people.length - 1].id = 'reed-late-heir';
  expect([...lateHeirParents(facts, reed.deaths, '1920-12-31')]).toEqual([]);
});

import { expect, test } from 'vitest';
import {
  alabamaParentNote, estateFactsByPerson, estateStatesByPerson, firstLand, stateLandAfterDeathEdit,
  stateLandAfterEstateFactsEdit, stateLandAfterEstateStateEdit,
} from './state-family-fields';

test('shows estate questions for each tract holder and possible heirs in that state', () => {
  const states = estateStatesByPerson(
    [{ holder: 'owner', state: 'NC' }, { holder: 'child', state: 'AL' },
      { holder: 'different-owner', state: 'FL' }],
    [
      { child: 'child', parent: 'owner', eligible: 'yes' },
      { child: 'grandchild', parent: 'child', eligible: 'yes' },
      { child: 'owner', parent: 'parent', eligible: 'yes' },
      { child: 'excluded', parent: 'child', eligible: 'no' },
    ],
    [{ partner: 'spouse', spouse: 'child' }],
  );
  expect(states).toEqual(new Map([
    ['owner', new Set(['NC'])], ['child', new Set(['NC', 'AL'])],
    ['grandchild', new Set(['NC', 'AL'])], ['spouse', new Set(['NC', 'AL'])],
  ]));
});

test('a changed set of estate states removes only the affected answers', () => {
  const fields = { primary: firstLand, extra: [], people: [
    { person: 'owner', born: '1940', complete: true, rights: true, parents: false, survival: true },
    { person: 'spouse', rights: false },
    { person: 'other-owner', rights: true },
  ] };
  const marriages = [{ partner: 'owner', spouse: 'spouse' }];
  const before = estateStatesByPerson([{ holder: 'owner', state: 'SC' }, { holder: 'other-owner', state: 'AL' }], [], marriages);
  const after = estateStatesByPerson([{ holder: 'owner', state: 'VA' }, { holder: 'other-owner', state: 'AL' }], [], marriages);
  expect(stateLandAfterEstateStateEdit(fields, before, after).people).toStrictEqual([
    { person: 'owner', born: '1940', complete: true }, { person: 'spouse' }, fields.people[2],
  ]);
});

test('adding, removing or moving a tract clears answers where it changes the estate states', () => {
  const fields = { primary: firstLand, extra: [], people: [
    { person: 'owner', rights: true }, { person: 'other-owner', rights: false },
  ] };
  const empty = estateStatesByPerson([], [], []);
  const held = estateStatesByPerson([{ holder: 'owner', state: 'SC' }], [], []);
  const moved = estateStatesByPerson([{ holder: 'other-owner', state: 'SC' }], [], []);
  for (const [before, after] of [[empty, held], [held, empty]]) {
    expect(stateLandAfterEstateStateEdit(fields, before, after).people).toStrictEqual([
      { person: 'owner' }, fields.people[1],
    ]);
  }
  expect(stateLandAfterEstateStateEdit(fields, held, moved).people).toStrictEqual([
    { person: 'owner' }, { person: 'other-owner' },
  ]);
});

test('child and marriage edits clear answers for the people who lose a state', () => {
  const fields = { primary: firstLand, extra: [], people: [
    { person: 'owner', rights: true }, { person: 'child', rights: true }, { person: 'spouse', rights: true },
  ] };
  const holdings = [{ holder: 'owner', state: 'SC' }] as const;
  const children = [{ child: 'child', parent: 'owner', eligible: 'yes' }];
  const marriages = [{ partner: 'child', spouse: 'spouse' }];
  const before = estateStatesByPerson(holdings, children, marriages);
  const childEdit = estateStatesByPerson(holdings, [{ ...children[0], eligible: 'no' }], marriages);
  expect(stateLandAfterEstateStateEdit(fields, before, childEdit).people).toStrictEqual([
    fields.people[0], { person: 'child' }, { person: 'spouse' },
  ]);
  const marriageEdit = estateStatesByPerson(holdings, children, []);
  expect(stateLandAfterEstateStateEdit(fields, before, marriageEdit).people).toStrictEqual([
    fields.people[0], fields.people[1], { person: 'spouse' },
  ]);
});

test('the same estate states in a different order keep the answers', () => {
  const fields = { primary: firstLand, extra: [], people: [
    { person: 'owner', rights: true, parents: false, survival: true },
  ] };
  const holdings = [{ holder: 'owner', state: 'SC' }, { holder: 'owner', state: 'AL' }] as const;
  const before = estateStatesByPerson(holdings, [], []);
  const after = estateStatesByPerson([holdings[1], holdings[0], holdings[1]], [], []);
  expect(stateLandAfterEstateStateEdit(fields, before, after)).toBe(fields);
});

test('Alabama names an unlinked heir only after the parent answer is Yes', () => {
  const family = {
    heirs: [
      { id: 'owner', name: 'Original holder' }, { id: 'spouse', name: 'Spouse' },
      { id: 'parent-a', name: 'First parent' }, { id: 'parent-b', name: 'Second parent' },
      { id: 'draft', name: ' ' },
    ],
    children: [{ child: 'owner', parent: 'parent-a' }, { child: 'parent-a', parent: 'parent-b' }],
    marriages: [{ partner: 'spouse', spouse: 'owner' }],
  };
  const answer = { person: 'owner', parents: true };
  expect(alabamaParentNote('Original holder', answer, family)).toBe(
    'No link to Original holder for Second parent. A parent counts only with a child link.',
  );
  expect(alabamaParentNote('Original holder', { person: 'owner' }, family)).toBeUndefined();
  expect(alabamaParentNote('Original holder', { ...answer, parents: false }, family)).toBeUndefined();
  family.children.push({ child: 'owner', parent: 'parent-b' });
  expect(alabamaParentNote('Original holder', answer, family)).toBeUndefined();
});

test('a changed death clears that person\'s estate answers and leaves no empty key behind', () => {
  const fields = { primary: firstLand, extra: [], people: [
    { person: 'a', complete: true, rights: true, parents: false, survival: true },
    { person: 'b', rights: true },
  ] };
  const after = stateLandAfterDeathEdit(fields, 'a', ['2024-06-01', '2024-06-01'], ['2024-06-02', '2024-06-02']);
  // A family file's reader refuses any key it doesn't expect, so a cleared answer's key must go.
  expect(after.people).toEqual([{ person: 'a', complete: true }, { person: 'b', rights: true }]);
  expect(Object.keys(after.people[0])).toEqual(['person', 'complete']);
  expect(stateLandAfterDeathEdit(fields, 'a', ['2024-06-01', '2024-06-01'], ['2024-06-01', '2024-06-01'])).toBe(fields);
});

// Test fixture people, by role only.
const lives = [
  { id: 'owner', evidence: 'died', day: '2026-01-01' },
  { id: 'child', evidence: 'alive', day: '2026-12-01' },
  { id: 'spouse', evidence: 'alive', day: '2026-12-01' },
];

test('a marriage added after the estate answer clears the answers of both spouses only', () => {
  const fields = { primary: firstLand, extra: [], people: [
    { person: 'owner', born: '1970', complete: true, rights: true },
    { person: 'spouse', rights: true, parents: true, survival: true },
    { person: 'child', complete: true, rights: false },
  ] };
  const before = estateFactsByPerson(lives, []);
  const after = estateFactsByPerson(lives, [{ partner: 'owner', spouse: 'spouse', sex: 'F' }]);
  expect(stateLandAfterEstateFactsEdit(fields, before, after).people).toStrictEqual([
    { person: 'owner', born: '1970', complete: true }, { person: 'spouse' }, fields.people[2],
  ]);
  // Removing the marriage, or changing the spouse's sex, is a change too.
  expect(stateLandAfterEstateFactsEdit(fields, after, before).people[0]).toStrictEqual(
    { person: 'owner', born: '1970', complete: true });
  const male = estateFactsByPerson(lives, [{ partner: 'owner', spouse: 'spouse', sex: 'M' }]);
  expect(stateLandAfterEstateFactsEdit(fields, after, male).people[2]).toBe(fields.people[2]);
  expect(stateLandAfterEstateFactsEdit(fields, after, male).people[0]).toStrictEqual(
    { person: 'owner', born: '1970', complete: true });
});

test('a change to who survives clears every estate answer', () => {
  const fields = { primary: firstLand, extra: [], people: [
    { person: 'owner', rights: true }, { person: 'child', parents: true, survival: true, born: '1990' },
  ] };
  const before = estateFactsByPerson(lives, []);
  for (const changed of [
    [lives[0], { ...lives[1], evidence: 'died' }, lives[2]],
    [lives[0], { ...lives[1], day: '2026-01-03' }, lives[2]],
    [lives[0], { ...lives[1], dayTo: '2026-12-31' }, lives[2]],
    [{ ...lives[0], day: '2026-01-02' }, lives[1], lives[2]],
    [lives[0], lives[1]],
  ]) {
    expect(stateLandAfterEstateFactsEdit(fields, before, estateFactsByPerson(changed, [])).people).toStrictEqual([
      { person: 'owner' }, { person: 'child', born: '1990' },
    ]);
  }
});

test('the same marriages and lives keep the answers, whatever the row order or names', () => {
  const fields = { primary: firstLand, extra: [], people: [{ person: 'owner', rights: true }, { person: 'child' }] };
  const marriages = [{ partner: 'owner', spouse: 'spouse', sex: 'F' }, { partner: 'child', spouse: 'other', sex: 'M' }];
  const before = estateFactsByPerson(lives, marriages);
  const named = lives.map((life) => ({ ...life, name: `${life.id} renamed` }));
  expect(stateLandAfterEstateFactsEdit(fields, before, estateFactsByPerson(named, [...marriages].reverse()))).toBe(fields);
  // A marriage of two other people leaves this person's answers alone.
  expect(stateLandAfterEstateFactsEdit(fields, before, estateFactsByPerson(lives, marriages.slice(0, 1)))).toBe(fields);
});

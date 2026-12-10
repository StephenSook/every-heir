import { expect, test } from 'vitest';
import {
  alabamaParentNote, estateFacts, estateStatesByPerson, firstLand, stateLandAfterDeathEdit,
  stateLandAfterEstateFactsEdit, stateLandAfterEstateStateEdit, stateLandAfterMarriageEdit,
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

// New York needs the same answer before it gives a spouse the whole tract (N.Y. EPTL § 5-1.2).
test('New York land asks the estate question of its holder and the people who could inherit it', () => {
  expect(estateStatesByPerson([{ holder: 'owner', state: 'NY' }], [], [{ partner: 'owner', spouse: 'spouse' }]))
    .toEqual(new Map([['owner', new Set(['NY'])], ['spouse', new Set(['NY'])]]));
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
const marriages = [{ partner: 'owner', spouse: 'spouse', sex: 'F' }];
const children = [{ child: 'child', parent: 'owner', eligible: 'yes' }, { child: 'owner', parent: 'parent', eligible: 'yes' }];
const answered = { primary: firstLand, extra: [], people: [
  { person: 'owner', born: '1970', complete: true, rights: true, parents: true, survival: true },
  { person: 'child', complete: true, rights: false },
  { person: 'spouse', born: '1990' },
] };
const cleared = [{ person: 'owner', born: '1970', complete: true }, { person: 'child', complete: true }, answered.people[2]];

test('any change to a death, a day known alive, a marriage or a child link clears every estate answer', () => {
  const before = estateFacts(lives, marriages, children);
  for (const after of [
    estateFacts([lives[0], { ...lives[1], evidence: 'died' }, lives[2]], marriages, children),
    estateFacts([lives[0], { ...lives[1], day: '2026-01-03' }, lives[2]], marriages, children),
    estateFacts([lives[0], { ...lives[1], dayTo: '2026-12-31' }, lives[2]], marriages, children),
    estateFacts([{ ...lives[0], day: '2026-01-02' }, lives[1], lives[2]], marriages, children),
    estateFacts(lives.slice(0, 2), marriages, children),
    estateFacts(lives, [], children),
    estateFacts(lives, [{ ...marriages[0], sex: 'M' }], children),
    estateFacts(lives, [...marriages, { partner: 'child', spouse: 'spouse', sex: 'F' }], children),
    // The owner's link to a parent goes, so an Alabama parent answer no longer holds.
    estateFacts(lives, marriages, children.slice(0, 1)),
    estateFacts(lives, marriages, [{ ...children[0], eligible: 'no' }, children[1]]),
  ]) {
    expect(after).not.toBe(before);
    expect(stateLandAfterEstateFactsEdit(answered, before, after).people).toStrictEqual(cleared);
  }
});

test('blank rows, names and row order change no estate answer', () => {
  const before = estateFacts(lives, marriages, children);
  for (const after of [
    estateFacts([...lives, { id: 'new-heir', evidence: '', day: '' }], marriages, children),
    estateFacts(lives, [...marriages, { partner: 'owner', spouse: '', sex: '' }], children),
    estateFacts(lives, marriages, [...children, { child: '', parent: '', eligible: '' }]),
    estateFacts(lives.map((life) => ({ ...life, name: `${life.id} renamed` })), marriages, [...children].reverse()),
  ]) {
    expect(after).toBe(before);
    expect(stateLandAfterEstateFactsEdit(answered, before, after)).toBe(answered);
  }
});

test('a fact change keeps a row with no estate answer as it was', () => {
  const fields = { primary: firstLand, extra: [], people: [{ person: 'owner', complete: true }] };
  expect(stateLandAfterEstateFactsEdit(fields, 'a', 'b')).toBe(fields);
});

test('a marriage edit clears the estate answers of everyone in the marriage, before and after', () => {
  const fields = { primary: firstLand, extra: [], people: [
    { person: 'owner', born: '1950', complete: true, rights: true },
    { person: 'first-spouse', rights: false, parents: true, survival: true },
    { person: 'child', rights: true },
  ] };
  expect(stateLandAfterMarriageEdit(fields, ['owner', 'first-spouse', 'owner', 'second-spouse']).people).toStrictEqual([
    { person: 'owner', born: '1950', complete: true }, { person: 'first-spouse' }, fields.people[2],
  ]);
  expect(stateLandAfterMarriageEdit(fields, ['', 'second-spouse'])).toBe(fields);
});

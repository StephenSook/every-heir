import { readFileSync } from 'node:fs';
import { expect, test } from 'vitest';
import { openFamilyValues, parseFamilyFile, saveFamilyValues, serializeFamilyFile, type FamilyFileValues } from './family-file';
import { stateLandAfterDeathEdit } from './state-family-fields';

const family: FamilyFileValues = {
  holder: ' First holder ',
  tract: 'Creek tract',
  share: ' 2 / 3 ',
  death: '1900-03-01 to 1900-03-02',
  heirs: [
    { name: 'Spouse', evidence: 'alive', day: '1904-02-29' },
    { name: 'Child', evidence: 'died', day: '1899-09-06' },
    { name: 'Child', evidence: 'alive', day: '1901-12-31' },
  ],
  marriages: [{ spouse: 1, sex: 'F' }],
  children: [
    { child: 2, parent: 'first-holder', eligible: 'yes' },
    { child: 3, parent: 2, eligible: 'no' },
  ],
  electionAnswer: 'child_part',
};
const file = { format: 'every-heir-family', version: 1, ...family };
const [heir] = family.heirs;
const [marriage] = family.marriages;
const [link] = family.children;

test('round-trips every field with only the format and version added', () => {
  const text = serializeFamilyFile(family);
  expect(JSON.parse(text)).toEqual(file);
  expect(parseFamilyFile(text)).toEqual(family);
});

test('round-trips one death date and unanswered choices', () => {
  const values: FamilyFileValues = {
    ...family, death: '1900-03-01', children: [{ ...link, eligible: '' }], electionAnswer: '',
  };
  expect(parseFamilyFile(serializeFamilyFile(values))).toEqual(values);
});

test("round-trips a marriage to an heir as partner, and reads a file without it as the first holder's", () => {
  const values: FamilyFileValues = { ...family, marriages: [{ spouse: 1, sex: 'F', partner: 3 }] };
  const text = serializeFamilyFile(values);
  expect(JSON.parse(text).marriages).toEqual([{ spouse: 1, sex: 'F', partner: 3 }]);
  expect(parseFamilyFile(text)).toEqual(values);
  expect(parseFamilyFile(serializeFamilyFile(family)).marriages[0]).not.toHaveProperty('partner');
});

test("keeps which widows an election answers for, and refuses a widow outside the heir list", () => {
  const values: FamilyFileValues = { ...family, electionFor: [1] };
  expect(parseFamilyFile(serializeFamilyFile(values))).toEqual(values);
  expect(() => parseFamilyFile(JSON.stringify({ ...file, electionFor: [4] })))
    .toThrow('The election names a widow outside the heir list.');
  expect(() => parseFamilyFile(JSON.stringify({ ...file, electionAnswer: '', electionFor: [1] })))
    .toThrow('The election names its widows but has no answer.');
});

test('round-trips a family with no heir or link rows', () => {
  const values: FamilyFileValues = { ...family, heirs: [], marriages: [], children: [], electionAnswer: '' };
  expect(parseFamilyFile(serializeFamilyFile(values))).toEqual(values);
});

test('round-trips a death range as died_to and reads a file without it as exact', () => {
  const ranged: FamilyFileValues = {
    ...family, heirs: [{ name: 'Widow', evidence: 'died', day: '1920-01-01', died_to: '1920-12-31' }, ...family.heirs.slice(1)],
  };
  const text = serializeFamilyFile(ranged);
  expect(JSON.parse(text).heirs[0]).toEqual({ name: 'Widow', evidence: 'died', day: '1920-01-01', died_to: '1920-12-31' });
  expect(parseFamilyFile(text)).toEqual(ranged);
  // An older file has no died_to: its dates read as exact, unchanged.
  expect(parseFamilyFile(JSON.stringify(file)).heirs[1]).toEqual({ name: 'Child', evidence: 'died', day: '1899-09-06' });
});

test('refuses a death range that ends before it starts, or one on a living heir', () => {
  const heirs = (row: Record<string, unknown>) => JSON.stringify({ ...file, heirs: [row] });
  expect(() => parseFamilyFile(heirs({ name: 'Widow', evidence: 'died', day: '1920-12-31', died_to: '1920-01-01' })))
    .toThrow("Heir 1's death range must start with the earlier date.");
  expect(() => parseFamilyFile(heirs({ name: 'Widow', evidence: 'died', day: '1920-01-01', died_to: '1920-13-01' })))
    .toThrow('Heir 1 needs died_to as a valid date in YYYY-MM-DD.');
  expect(() => parseFamilyFile(heirs({ name: 'Child', evidence: 'alive', day: '1920-01-01', died_to: '1920-12-31' })))
    .toThrow('Heir 1 has a died_to date, but only an heir who died can have one.');
});

test('opens and saves the shared round-trip file unchanged, and refuses its backwards range', () => {
  // Written from the Reed export by web/tests/fixtures/family-file-roundtrip.py (docs/family-format.md).
  const shared = JSON.parse(readFileSync(new URL('../../tests/fixtures/family-file-roundtrip.json', import.meta.url), 'utf8')) as {
    file: object; refused: { file: object; message: string }[];
  };
  const text = JSON.stringify(shared.file);
  expect(JSON.parse(serializeFamilyFile(parseFamilyFile(text)))).toEqual(shared.file);
  expect(shared.refused.length).toBeGreaterThan(0);
  for (const { file: refused, message } of shared.refused) {
    expect(() => parseFamilyFile(JSON.stringify(refused))).toThrow(message);
  }
});

test('saving and reopening the form keeps every family field', () => {
  const { file } = JSON.parse(readFileSync(new URL('../../tests/fixtures/family-file-roundtrip.json', import.meta.url), 'utf8')) as {
    file: object;
  };
  const original = parseFamilyFile(JSON.stringify(file));
  const withIds = (prefix: string) => {
    let next = 0;
    return () => `${prefix}-${++next}`;
  };
  const form = openFamilyValues(original, withIds('first'));
  const saved = saveFamilyValues(form);
  expect(saved).toEqual(original);

  const reopened = openFamilyValues(saved, withIds('reopened'));
  const [widow, child] = reopened.heirs;
  expect(reopened.marriages).toEqual([{ id: 'reopened-3', partner: 'first-holder', spouse: widow.id, sex: 'F' }]);
  expect(reopened.children).toEqual([{ id: 'reopened-4', child: child.id, parent: 'first-holder', eligible: 'yes' }]);
  expect(reopened.election).toEqual({ answer: 'child_part', widows: [widow.id] });
  expect(saveFamilyValues(reopened)).toEqual(saved);
});

test('saves and reopens the first holder as a child with a birth date', () => {
  const draft = openFamilyValues({ ...family, children: [] }, () => 'unused');
  const parent = { id: 'parent', name: 'Parent', evidence: 'died', day: '1899-09-06' } as const;
  const saved = saveFamilyValues({ ...draft, heirs: [parent], marriages: [],
    children: [{ id: 'link', child: 'first-holder', parent: parent.id, eligible: 'yes' }],
    stateLand: {
      primary: { state: 'GA', homestead: [] },
      extra: [{ state: 'FL', name: 'Other tract', share: '1/1', holder: parent.id,
        homestead: [{ person: parent.id, answer: false }] }],
      people: [{ person: 'first-holder', born: '1870-06-01' }, { person: parent.id, complete: true }],
    },
  });
  expect(saved.children).toEqual([{ child: 'first-holder', parent: 1, eligible: 'yes' }]);
  expect(saved.stateLand?.people[0]).toEqual({ person: 0, born: '1870-06-01' });

  const ids = ['reopened-parent', 'reopened-link'];
  const reopened = openFamilyValues(parseFamilyFile(serializeFamilyFile(saved)), () => ids.shift()!);
  expect(reopened.children).toEqual([{ id: 'reopened-link', child: 'first-holder', parent: 'reopened-parent', eligible: 'yes' }]);
  expect(reopened.stateLand?.people[0]).toEqual({ person: 'first-holder', born: '1870-06-01' });
  expect(saveFamilyValues(reopened)).toEqual(saved);
});

test('keeps estate answers by row number and opens older state files without adding answers', () => {
  const original: FamilyFileValues = {
    ...family, electionAnswer: '',
    stateLand: {
      primary: { state: 'AL', homestead: [] }, extra: [],
      people: [{ person: 0, complete: true }, { person: 2, born: '1850' }],
    },
  };
  const reopen = (values: FamilyFileValues) => {
    let id = 0;
    return openFamilyValues(parseFamilyFile(serializeFamilyFile(values)), () => `row-${++id}`);
  };
  expect(reopen(original).stateLand?.people).toEqual([
    { person: 'first-holder', complete: true }, { person: 'row-2', born: '1850' },
  ]);
  const draft = reopen(original);
  draft.stateLand!.people = [
    { person: 'first-holder', complete: true, rights: true, parents: false },
    { person: draft.heirs[1].id, born: '1850', rights: false, parents: true, survival: true },
  ];
  const saved = saveFamilyValues(draft);
  expect(saved.stateLand?.people).toEqual([
    { person: 0, complete: true, rights: true, parents: false },
    { person: 2, born: '1850', rights: false, parents: true, survival: true },
  ]);
  expect(reopen(saved).stateLand?.people).toEqual(draft.stateLand?.people);
});

test.each([
  { edit: 'changes the date', day: '2024-06-02' },
  { edit: 'changes only the range end', day: '2024-06-01', dayTo: '2024-06-03' },
  { edit: 'makes the range exact', day: '2024-06-01' },
  { edit: 'replaces a death with a day known alive' },
])('drops death-specific answers from the saved family when an heir $edit', ({ day, dayTo }) => {
  const holderAnswer = { person: 0, answer: false };
  const heirAnswer = { person: 1, answer: false };
  const original: FamilyFileValues = {
    ...family, death: '2024-10-01', marriages: [], children: [], electionAnswer: '',
    heirs: [{ name: 'Owner', evidence: 'died', day: '2024-06-01', died_to: '2024-06-02' }],
    stateLand: {
      primary: { state: 'FL', homestead: [holderAnswer, heirAnswer] },
      extra: [{ state: 'FL', name: 'Other tract', share: '1/1', holder: 1, homestead: [heirAnswer] }],
      people: [
        { person: 0, rights: true, parents: true, survival: true },
        { person: 1, born: '1950', complete: true, rights: false, parents: true, survival: true },
      ],
    },
  };
  const draft = openFamilyValues(original, () => 'owner');
  const [heir] = draft.heirs;
  const before = [heir.day, heir.dayTo ?? heir.day] as const;
  const after = day ? [day, dayTo ?? day] as const : undefined;
  expect(stateLandAfterDeathEdit(draft.stateLand!, heir.id, before, [...before])).toBe(draft.stateLand);
  const edited: typeof heir = { ...heir, evidence: day ? 'died' : 'alive', day: day ?? '2025-01-01', dayTo };
  const saved = parseFamilyFile(serializeFamilyFile(saveFamilyValues({
    ...draft, heirs: [edited], stateLand: stateLandAfterDeathEdit(draft.stateLand!, heir.id, before, after),
  })));
  expect(saved.stateLand).toEqual({
    primary: { state: 'FL', homestead: [holderAnswer] },
    extra: [{ state: 'FL', name: 'Other tract', share: '1/1', holder: 1, homestead: [] }],
    people: [original.stateLand!.people[0], { person: 1, born: '1950', complete: true }],
  });
  const reopened = openFamilyValues(saved, () => 'reopened-owner');
  expect(reopened.stateLand?.primary.homestead).toEqual([{ person: 'first-holder', answer: false }]);
  expect(reopened.stateLand?.extra[0].homestead).toEqual([]);
});

test('refuses bad JSON in one line', () => {
  expect(() => parseFamilyFile('{')).toThrow(new Error('This file is not valid JSON.'));
});

test.each<[string, unknown, string]>([
  ['a non-object file', [], 'This file is not an Every Heir family file.'],
  ['a wrong format', { ...file, format: 'other' }, 'This file is not an Every Heir family file.'],
  ['an unknown version', { ...file, version: 2 }, 'This family file version is not supported.'],
  ['a text version', { ...file, version: '1' }, 'This family file version is not supported.'],
  ['a missing holder', { ...file, holder: undefined }, 'First holder needs one line of text.'],
  ['a long holder name', { ...file, holder: 'a'.repeat(101) }, 'First holder is longer than 100 characters.'],
  ['a tract with a line break', { ...file, tract: 'Creek\ntract' }, 'Tract name needs one line of text.'],
  ['a long tract name', { ...file, tract: 'a'.repeat(101) }, 'Tract name is longer than 100 characters.'],
  ['a numeric share', { ...file, share: 1 }, 'First holder share needs one line of text.'],
  ['a share in the wrong form', { ...file, share: '0.5' }, 'Enter the share as a fraction, such as 1/1.'],
  ['a long share', { ...file, share: `1/${'9'.repeat(44)}` }, 'First holder share is longer than 45 characters.'],
  ['a date with the wrong type', { ...file, death: ['1900-03-01'] }, 'Date of death or range needs one line of text.'],
  ['a long death range', { ...file, death: '1900-03-01  to 1900-03-02' }, 'Date of death or range is longer than 24 characters.'],
  ['a short date', { ...file, death: '1900-3-01' }, 'Enter the death date as YYYY-MM-DD, or join two dates with "to".'],
  ['an impossible date', { ...file, death: '1900-02-29' }, 'Enter the death date as YYYY-MM-DD, or join two dates with "to".'],
  ['a backward range', { ...file, death: '1900-03-02 to 1900-03-01' }, 'The death range must start with the earlier date.'],
  ['heirs in an object', { ...file, heirs: {} }, 'Heirs must be a list.'],
  ['an heir that is not an object', { ...file, heirs: [null] }, 'Heir 1 has an invalid row.'],
  ['a long heir name', { ...file, heirs: [{ ...heir, name: 'a'.repeat(101) }] }, 'Heir 1 name is longer than 100 characters.'],
  ['a missing heir name', { ...file, heirs: [{ ...heir, name: '' }] }, 'Heir 1 name needs one line of text.'],
  ['an unknown kind of evidence', { ...file, heirs: [{ ...heir, evidence: 'born' }] }, 'Heir 1 needs survival evidence.'],
  ['a missing evidence date', { ...file, heirs: [heir, heir, { ...heir, day: undefined }] }, 'Heir 3 has no evidence date.'],
  ['an empty evidence date', { ...file, heirs: [{ ...heir, day: '' }] }, 'Heir 1 has no evidence date.'],
  ['an evidence date in year zero', { ...file, heirs: [{ ...heir, day: '0000-01-01' }] }, 'Heir 1 needs a valid evidence date in YYYY-MM-DD.'],
  ['an extra heir field', { ...file, heirs: [{ ...heir, id: 'court-id' }] }, 'Heir 1 has an extra field.'],
  ['marriages in an object', { ...file, marriages: {} }, 'Marriages must be a list.'],
  ['a marriage that is not an object', { ...file, marriages: ['married'] }, 'Marriage 1 has an invalid row.'],
  ['a spouse outside the list', { ...file, marriages: [{ ...marriage, spouse: 4 }] }, 'Marriage 1 needs a spouse from the heir list.'],
  ['an unknown spouse sex', { ...file, marriages: [{ ...marriage, sex: 'X' }] }, "Marriage 1 needs the spouse's sex."],
  ['an extra marriage field', { ...file, marriages: [{ ...marriage, id: 'court-id' }] }, 'Marriage 1 has an extra field.'],
  ['a partner outside the list', { ...file, marriages: [{ ...marriage, partner: 4 }] }, 'Marriage 1 needs a partner from the heir list.'],
  ['a spouse married to themself', { ...file, marriages: [{ ...marriage, partner: 1 }] }, 'Marriage 1 needs two different people.'],
  ['child links in an object', { ...file, children: {} }, 'Child links must be a list.'],
  ['a child link that is not an object', { ...file, children: [[]] }, 'Child link 1 has an invalid row.'],
  ['a child given as text', { ...file, children: [{ ...link, child: '2' }] }, 'Child link 1 needs a child from the heir list.'],
  ['a parent outside the list', { ...file, children: [{ ...link, parent: 0 }] }, 'Child link 1 needs a parent from the family.'],
  ['an unknown eligibility answer', { ...file, children: [{ ...link, eligible: true }] }, 'Child link 1 has an invalid eligibility answer.'],
  ['an extra child link field', { ...file, children: [{ ...link, id: 'court-id' }] }, 'Child link 1 has an extra field.'],
  ['an unknown election answer', { ...file, electionAnswer: 'yes' }, "The widow's election answer is invalid."],
  ['an extra file field', { ...file, savedAt: '2000-01-01' }, 'This family file has an extra field.'],
  ['two problems', { ...file, death: '1900-02-29', electionAnswer: null }, 'Enter the death date as YYYY-MM-DD, or join two dates with "to".'],
])('refuses %s', (_name, value, message) => {
  expect(() => parseFamilyFile(JSON.stringify(value))).toThrow(new Error(message));
});

test('does not save a family that could not be opened', () => {
  expect(() => serializeFamilyFile({ ...family, heirs: [heir, heir, { ...heir, day: '' }] }))
    .toThrow(new Error('Heir 3 has no evidence date.'));
});

import { readFileSync } from 'node:fs';
import { expect, test } from 'vitest';
import { facts } from '../../../data/export/reed-v-norman.json';
import { parseFamilyFile } from '../ui/family-file';
import { completeGedcomFamily, parseGedcom, refusalText, type GedcomAnswers } from './parse';

// The page's own sample, made from the Reed export by web/scripts/reed-gedcom.py.
const reed = readFileSync(new URL('./sample/reed-v-norman.ged', import.meta.url), 'utf8');

// Small test inputs, not family records.
function gedcom(body: string, version = '5.5.1') {
  return ['0 HEAD', '1 GEDC', '2 VERS ' + version, body, '0 TRLR', ''].join('\n');
}

function person(id: string, events: string) {
  return '0 @' + id + '@ INDI\n1 NAME Test /' + id + '/\n' + events;
}

const holder = person('A', '1 DEAT\n2 DATE 1 JAN 1900');
const spouse = person('B', '1 SEX F\n1 BIRT\n2 DATE 1 JAN 1870');
const child = person('C', '1 BIRT\n2 DATE 1 JAN 1890');
const marriage = '0 @F@ FAM\n1 HUSB @A@\n1 WIFE @B@\n1 MARR';

const answers: GedcomAnswers = { first_holder: '@A@', land_name: 'Test land', starting_share: '1/1' };
// Every living person is asked when they were last known alive; a birth is never that day.
const aliveIn1950 = (...ids: string[]): GedcomAnswers =>
  ({ ...answers, known_alive: Object.fromEntries(ids.map((id) => [id, '1950-01-01'])) });

function parsed(text: string) {
  const result = parseGedcom(text);
  if ('refused' in result) throw new Error(JSON.stringify(result.refused));
  return result;
}

function imported(text: string, input = answers) {
  const { draft, notes } = parsed(text);
  const result = completeGedcomFamily(draft, input);
  if ('refused' in result) throw new Error(JSON.stringify(result.refused));
  const { family } = result;
  // A death the file gives no date or range for comes through blank: the form holds it until the
  // date is entered, a family file never does. Everything else is a valid family file.
  const day = '2000-01-01';
  const filled = { ...family, death: family.death || day, heirs: family.heirs.map((heir) => ({ ...heir, day: heir.day || day })) };
  expect(parseFamilyFile(JSON.stringify({ format: 'every-heir-family', version: 1, ...filled }))).toEqual(filled);
  return { family, notes };
}

test.each([
  ['29 FEB 1904', '1904-02-29'],
  ['1904', '1904-01-01 to 1904-12-31'],
  ['FEB 1904', '1904-02-01 to 1904-02-29'],
  ['BET NOV 1903 AND FEB 1904', '1903-11-01 to 1904-02-29'],
  ['FROM 3 JAN 1904 TO 5 JAN 1904', '1904-01-03 to 1904-01-05'],
  // No later than March 1904 (GEDCOM 7), which holds 5.5.1's before March 1904.
  ['BEF MAR 1904', '1903-02-02 to 1904-03-31'],
  ['@#DGREGORIAN@ 1 JAN 1904', '1904-01-01'],
])('maps death date %s to %s', (date, expected) => {
  expect(imported(gedcom(person('A', '1 BIRT\n2 DATE 2 FEB 1903\n1 DEAT\n2 DATE ' + date))).family.death)
    .toBe(expected);
});

test('uses the earliest possible birth as the lower bound for a death before a date', () => {
  const { family } = imported(gedcom(person('A', '1 BIRT\n2 DATE FEB 1904\n1 DEAT\n2 DATE BEF MAR 1904')));
  expect(family.death).toBe('1904-02-01 to 1904-03-31');
});

test('keeps an heir death as a range and asks a living heir with an exact birth for a day known alive', () => {
  const source = gedcom([holder, person('B', '1 DEAT\n2 DATE 1904'), child].join('\n'));
  // The exact birth is not a day known alive: it would let a child born after a death read as
  // having outlived it.
  const { draft, questions } = parsed(source);
  expect(draft.knownAlivePersonIds).toEqual(['@C@']);
  expect(questions.at(-1)).toMatchObject({ kind: 'known_alive', person: 'Test C' });
  const { family } = imported(source, aliveIn1950('@C@'));
  expect(family.heirs).toEqual([
    { name: 'Test B', evidence: 'died', day: '1904-01-01', died_to: '1904-12-31' },
    { name: 'Test C', evidence: 'alive', day: '1950-01-01' },
  ]);
  // Without that answer the import stops instead of using the birth.
  expect(completeGedcomFamily(draft, answers)).toMatchObject({ refused: [{ code: 'invalid_date' }] });
});

// The form keeps no births, so a birth that could fall on or after a death the person would
// inherit from stops the import once the holder is chosen, naming both people.
function refusedAfterHolder(source: string, input: GedcomAnswers) {
  const result = completeGedcomFamily(parsed(source).draft, input);
  if (!('refused' in result)) throw new Error('expected a refusal');
  const [refusal] = result.refused;
  return { ...refusal, record: source.split('\n')[refusal.line! - 1] };
}

test('stops on a child who may have been born after a parent died, naming both', () => {
  const link = '0 @F@ FAM\n1 HUSB @A@\n1 CHIL @C@';
  expect(refusedAfterHolder(gedcom([holder, person('C', '1 BIRT\n2 DATE 1 MAR 1900'), link].join('\n')), aliveIn1950('@C@')))
    .toEqual({ code: 'born_after_death', record: '0 @C@ INDI', line: expect.any(Number),
      reason: 'Test C may have been born after Test A died. The family form cannot keep birth dates, so it cannot work out that share.' });
  // A birth range that could fall on either side of the death stops too.
  expect(refusedAfterHolder(gedcom([holder, person('C', '1 BIRT\n2 DATE 1900'), link].join('\n')), aliveIn1950('@C@')))
    .toMatchObject({ code: 'born_after_death', record: '0 @C@ INDI' });
});

test('a child whose own death shows they died before the parent imports, whatever the birth range', () => {
  // The engine reads the earlier death first, so the birth range never decides this child's share.
  const child = person('C', '1 BIRT\n2 DATE BET 1898 AND 1900\n1 DEAT\n2 DATE 1 DEC 1899');
  const sibling = person('S', '1 BIRT\n2 DATE 1 JAN 1890');
  const source = gedcom([holder, child, sibling, '0 @F@ FAM\n1 HUSB @A@\n1 CHIL @C@\n1 CHIL @S@'].join('\n'));
  expect(imported(source, aliveIn1950('@S@')).family.heirs.map(({ name }) => name)).toEqual(['Test C', 'Test S']);
});

test('stops on a spouse who may have been born after the holder died, with or without a marriage date', () => {
  const late = person('B', '1 SEX F\n1 BIRT\n2 DATE 1 MAR 1900');
  expect(refusedAfterHolder(gedcom([holder, late, marriage].join('\n')), aliveIn1950('@B@')))
    .toMatchObject({ code: 'born_after_death', record: '0 @B@ INDI', reason: expect.stringMatching(/^Test B may have been born after Test A died\./) });
});

test("stops on a parent who may have been born after their child died, on the holder's side", () => {
  // The holder's widow inherits, dies in 2015, and her recorded father, born after her death, would
  // inherit from her (in 2015 the engine refuses born_after given the birth, and gives him 1/1 without it).
  const widow = person('B', '1 SEX F\n1 DEAT\n2 DATE 2015');
  const father = person('Q', '1 BIRT\n2 DATE 2016');
  const source = gedcom([holder, widow, father, marriage, '0 @G@ FAM\n1 HUSB @Q@\n1 CHIL @B@'].join('\n'));
  expect(refusedAfterHolder(source, aliveIn1950('@Q@')))
    .toMatchObject({ code: 'born_after_death', record: '0 @Q@ INDI', reason: expect.stringMatching(/^Test Q may have been born after Test B died\./) });
});

test('a parent born after the death of a child who died before the holder imports', () => {
  // That child never held this land, so the parent can't inherit it from them.
  const late = person('A', '1 DEAT\n2 DATE 1 JAN 2010');
  const child = person('C', '1 BIRT\n2 DATE BET 1970 AND 2005');
  const grandchild = person('G', '1 DEAT\n2 DATE 2004');
  const source = gedcom([late, child, grandchild, '0 @F1@ FAM\n1 HUSB @A@\n1 CHIL @C@', '0 @F2@ FAM\n1 HUSB @C@\n1 CHIL @G@'].join('\n'));
  expect(imported(source, { ...answers, known_alive: { '@C@': '2011-01-01' } }).family.heirs.map(({ name }) => name))
    .toEqual(['Test C', 'Test G']);
});

test("a dated marriage shows the spouse was born before the holder's death", () => {
  const late = person('A', '1 DEAT\n2 DATE 1 JAN 2010');
  const spouseRange = person('B', '1 SEX F\n1 BIRT\n2 DATE BET 1970 AND 2010');
  const dated = '0 @F@ FAM\n1 HUSB @A@\n1 WIFE @B@\n1 MARR\n2 DATE 2000';
  expect(imported(gedcom([late, spouseRange, dated].join('\n')), { ...answers, known_alive: { '@B@': '2011-01-01' } })
    .family.marriages).toEqual([{ spouse: 1, sex: 'F' }]);
  // Without the marriage date the same birth range stops the import.
  expect(refusedAfterHolder(gedcom([late, spouseRange, marriage].join('\n')), { ...answers, known_alive: { '@B@': '2011-01-01' } }))
    .toMatchObject({ code: 'born_after_death', record: '0 @B@ INDI' });
});

test('stops on a child recorded as born before their parent', () => {
  const parent = person('P', '1 BIRT\n2 DATE 1 JAN 1880\n1 DEAT\n2 DATE 1 JAN 1950');
  const child = person('C', '1 BIRT\n2 DATE 1 JAN 1870');
  const source = gedcom([holder, parent, child, '0 @F1@ FAM\n1 HUSB @A@\n1 CHIL @P@', '0 @F2@ FAM\n1 HUSB @P@\n1 CHIL @C@'].join('\n'));
  expect(refusedAfterHolder(source, aliveIn1950('@C@')))
    .toMatchObject({ code: 'born_before_parent', record: '0 @C@ INDI', reason: 'Test C is recorded as born before Test P, their parent.' });
});

test('a late birth in a family not linked to the chosen holder does not stop the import', () => {
  const other = [person('X', '1 DEAT\n2 DATE 1 JAN 1950'), person('Y', '1 BIRT\n2 DATE 1 MAR 1950'), '0 @G@ FAM\n1 HUSB @X@\n1 CHIL @Y@'];
  const source = gedcom([holder, child, '0 @F@ FAM\n1 HUSB @A@\n1 CHIL @C@', ...other].join('\n'));
  const input = { ...answers, known_alive: { '@C@': '1950-01-01', '@Y@': '2000-01-01' } };
  expect(imported(source, input).family.holder).toBe('Test A');
  // Chosen as the holder, that family's late birth stops it.
  expect(refusedAfterHolder(source, { ...input, first_holder: '@X@' }))
    .toMatchObject({ code: 'born_after_death', record: '0 @Y@ INDI' });
});

test('a grandchild born after the holder died, while the parent lived, is asked for a day known alive', () => {
  const parent = person('P', '1 BIRT\n2 DATE 1 JAN 1880');
  const grandchild = person('G', '1 BIRT\n2 DATE 1 JAN 1920');
  const source = gedcom([holder, parent, grandchild,
    '0 @F1@ FAM\n1 HUSB @A@\n1 CHIL @P@', '0 @F2@ FAM\n1 HUSB @P@\n1 CHIL @G@'].join('\n'));
  expect(parsed(source).draft.knownAlivePersonIds).toEqual(['@P@', '@G@']);
  expect(imported(source, aliveIn1950('@P@', '@G@')).family.heirs.map(({ name, day }) => [name, day]))
    .toEqual([['Test P', '1950-01-01'], ['Test G', '1950-01-01']]);
});

test('accepts GEDCOM 7, a BOM, CRLF, and legacy text continuations', () => {
  const source = gedcom(
    '0 @A@ INDI\n1 NAME Anne /Ro\n2 CONC binson/\n2 CONT Jr.\n1 NOTE Ignore\n2 CONT this.\n1 DEAT\n2 DATE GREGORIAN 2 JAN 1900',
    '7.0',
  );
  const { family, notes } = imported('\uFEFF' + source.replaceAll('\n', '\r\n'));
  expect(family.holder).toBe('Anne Robinson Jr.');
  expect(family.death).toBe('1900-01-02');
  expect(notes.join(' ')).toMatch(/notes/i);
});

test('asks for the holder, land name and share even with one candidate', () => {
  const source = gedcom([holder, child, '0 @F@ FAM\n1 HUSB @A@\n1 CHIL @C@'].join('\n'));
  const result = parsed(source);
  expect(result).not.toHaveProperty('family');
  expect(result.questions).toEqual([
    { kind: 'first_holder', prompt: expect.any(String), candidates: [{ name: 'Test A', died: '1900-01-01' }] },
    { kind: 'land_name', prompt: expect.any(String) },
    { kind: 'starting_share', prompt: expect.stringContaining('1/1') },
    { kind: 'known_alive', person: 'Test C', prompt: expect.any(String) },
  ]);
  for (const { prompt } of result.questions) expect(prompt).toMatch(/^[^\r\n]+$/);

  const { family, notes } = imported(source, { ...aliveIn1950('@C@'), starting_share: '2/3' });
  expect(family.share).toBe('2/3');
  expect(family.tract).toBe('Test land');
  expect(family.children).toEqual([{ child: 1, parent: 'first-holder', eligible: '' }]);
  expect(family.electionAnswer).toBe('');
  expect(notes.join(' ')).not.toMatch(/inherit/);
  expect(result.missing).toEqual([
    'Who first held the land, its name and their share. Answer below.',
    'The last day each living person was known alive. Answer below.',
    'Whether each child can inherit from each parent. The form asks.',
  ]);
});

test('lists parentless people with death dates in date order and uses the chosen holder', () => {
  const source = gedcom([
    person('D', '1 DEAT\n2 DATE 1904'), holder, person('C', '1 DEAT\n2 DATE 1895'),
    spouse, '0 @F@ FAM\n1 HUSB @A@\n1 CHIL @C@',
  ].join('\n'));
  expect(parsed(source).questions[0]).toMatchObject({ candidates: [
    { name: 'Test A', died: '1900-01-01' }, { name: 'Test D', died: '1904-01-01 to 1904-12-31' },
  ] });
  const { family } = imported(source, { ...aliveIn1950('@B@'), first_holder: '@D@' });
  expect(family.holder).toBe('Test D');
  expect(family.children).toEqual([{ child: 2, parent: 1, eligible: '' }]);
});

const livingSource = gedcom([holder, person('B', ''), person('C', '1 BIRT\n2 DATE FEB 1890')].join('\n'));

test('asks for each missing day and keeps answers for people with the same name apart', () => {
  const source = livingSource.replace('Test /C/', 'Test /B/');
  const { draft, questions } = parsed(source);
  expect(questions.slice(3)).toEqual(Array.from({ length: 2 }, () => ({
    kind: 'known_alive', person: 'Test B',
    prompt: "When did you last know Test B was alive? Today's date is fine if they are alive today.",
  })));
  expect(draft.knownAlivePersonIds).toEqual(['@B@', '@C@']);
  expect(imported(source, { ...answers, known_alive: { '@B@': '1901-01-02', '@C@': '1890-02-01' } }).family.heirs)
    .toEqual([
      { name: 'Test B', evidence: 'alive', day: '1901-01-02' },
      { name: 'Test B', evidence: 'alive', day: '1890-02-01' },
    ]);
});

test.each(['1890', '1900-02-29', '0000-01-01', ''])('refuses a bad known-alive answer %j', (day) => {
  const { draft } = parsed(livingSource);
  expect(completeGedcomFamily(draft, { ...answers, known_alive: { '@B@': day } }))
    .toMatchObject({ refused: [{ code: 'invalid_date' }] });
});

test('refuses a missing known-alive answer and a day before the earliest possible birth', () => {
  const { draft } = parsed(livingSource);
  expect(completeGedcomFamily(draft, answers)).toMatchObject({ refused: [{ code: 'invalid_date' }] });
  expect(completeGedcomFamily(draft, { ...answers, known_alive: { '@B@': '1901-01-02', '@C@': '1890-01-31' } }))
    .toMatchObject({ refused: [{ code: 'alive_before_birth' }] });
});

test.each([
  '1', '', '0/1', '1/0', '2/1', '-1/2', '9007199254740993/9007199254740992', '1\n/1', '1'.repeat(46) + '/1',
])('refuses a bad share answer %j', (starting_share) => {
  const { draft } = parsed(gedcom(holder));
  expect(completeGedcomFamily(draft, { ...answers, starting_share })).toMatchObject({ refused: [{ code: 'invalid_share' }] });
});

test.each(['', 'Land\nName', 'x'.repeat(101)])('refuses a bad land name %j', (land_name) => {
  const { draft } = parsed(gedcom(holder));
  expect(completeGedcomFamily(draft, { ...answers, land_name })).toMatchObject({ refused: [{ code: 'invalid_land_name' }] });
});

test.each(['@MISSING@', '@C@', ''])('refuses a holder outside the candidates %j', (first_holder) => {
  const { draft } = parsed(livingSource);
  expect(completeGedcomFamily(draft, { ...answers, first_holder })).toMatchObject({ refused: [{ code: 'invalid_holder' }] });
});

test('refuses a chosen holder with a recorded parent at completion', () => {
  const { draft, questions } = parsed(gedcom([holder, child, '0 @F@ FAM\n1 HUSB @C@\n1 CHIL @A@'].join('\n')));
  expect(questions[0]).toMatchObject({ candidates: [] });
  expect(completeGedcomFamily(draft, answers)).toMatchObject({ refused: [{ code: 'holder_is_child', line: 14 }] });
});

test('checks which spouse needs a known sex after the holder is chosen', () => {
  const source = gedcom([holder, spouse.replace('SEX F', 'SEX U'), marriage].join('\n'));
  const { draft } = parsed(source);
  expect(completeGedcomFamily(draft, aliveIn1950('@B@'))).toMatchObject({ refused: [{ code: 'unknown_spouse_sex', line: 10 }] });
});

test('refuses a marriage between heirs whose possible death dates overlap', () => {
  const source = gedcom([
    holder, person('B', '1 SEX M\n1 DEAT\n2 DATE 1901'), person('C', '1 SEX F\n1 DEAT\n2 DATE 1901'),
    '0 @F@ FAM\n1 HUSB @B@\n1 WIFE @C@\n1 MARR',
  ].join('\n'));
  const { draft } = parsed(source);
  expect(completeGedcomFamily(draft, answers)).toMatchObject({ refused: [{ code: 'unsupported_marriage' }] });
});

test('refuses a completed draft that fails the family file checks', () => {
  const { draft } = parsed(gedcom(holder));
  draft.people[0].name = '';
  expect(completeGedcomFamily(draft, answers)).toMatchObject({ refused: [{ code: 'invalid_family_file' }] });
});

test('completes the Reed family with answers from the court export', () => {
  const opening = facts.held[0];
  const people = new Map(facts.people.map((entry) => [entry.id, entry]));
  const first = people.get(opening.person)!;
  const tract = facts.tracts.find(({ id }) => id === opening.tract)!;
  // Without J. C. Reed's day known alive, the review asks for it.
  const source = reed.replace('2 DATE MAR 1883\n1 EVEN\n2 TYPE Known alive\n2 DATE 27 JAN 1923\n', '2 DATE MAR 1883\n');
  expect(source).not.toBe(reed);
  const { draft, questions } = parsed(source);
  expect(questions.map(({ kind }) => kind)).toEqual(['first_holder', 'land_name', 'starting_share', 'known_alive']);
  const holderQuestion = questions[0];
  if (holderQuestion.kind !== 'first_holder') throw new Error('Missing holder question.');
  const firstIndex = holderQuestion.candidates.findIndex(({ name }) => name === first.name);
  expect(firstIndex).toBeGreaterThanOrEqual(0);
  const reedAnswers = {
    first_holder: draft.holderCandidateIds[firstIndex], land_name: tract.name, starting_share: `${opening.num}/${opening.den}`,
  };
  expect(draft.knownAlivePersonIds).toEqual(['@JC-REED@']);
  const { family } = imported(source, {
    ...reedAnswers,
    known_alive: { '@JC-REED@': people.get('jc-reed')!.alive_on! },
  });
  expect(imported(reed, reedAnswers).family).toEqual(family);
  const expectedHeirs = facts.people.filter(({ id }) => id !== first.id).map(({ name, alive_on, died_from, died_to }) =>
    died_from ? { name, evidence: 'died', day: died_from, died_to } : { name, evidence: 'alive', day: alive_on });
  const name = (row: number | 'first-holder') => row === 'first-holder' ? family.holder : family.heirs[row - 1].name;
  const pair = (left: string, right: string) => JSON.stringify([left, right]);

  expect(family.holder).toBe(first.name);
  expect(family.death).toBe(first.died_from + ' to ' + first.died_to);
  expect(family.tract).toBe(tract.name);
  expect(family.share).toBe(`${opening.num}/${opening.den}`);
  expect(family.electionAnswer).toBe('');
  expect(family.children.every(({ eligible }) => eligible === '')).toBe(true);
  expect(family.heirs.toSorted((a, b) => a.name.localeCompare(b.name)))
    .toEqual(expectedHeirs.toSorted((a, b) => a.name.localeCompare(b.name)));
  expect(family.children.map(({ child, parent }) => pair(name(child), name(parent))).sort())
    .toEqual(facts.child_of.map(({ child, parent }) => pair(people.get(child)!.name, people.get(parent)!.name)).sort());
  expect(family.marriages.map(({ spouse, partner, sex }) => ({ partner: name(partner ?? 'first-holder'), spouse: name(spouse), sex })))
    .toEqual(facts.married.map(({ a, b }) => ({ partner: people.get(a)!.name, spouse: people.get(b)!.name, sex: people.get(b)!.sex })));
});

test('keeps remarriages proven to follow a previous spouse death', () => {
  const { family } = imported(gedcom([
    holder, person('B', '1 SEX F\n1 DEAT\n2 DATE 1904'), person('C', '1 SEX M\n1 DEAT\n2 DATE 1910'),
    marriage, '0 @G@ FAM\n1 HUSB @C@\n1 WIFE @B@\n1 MARR\n2 DATE 1901',
  ].join('\n')));
  expect(family.marriages).toEqual([{ spouse: 1, sex: 'F' }, { spouse: 2, sex: 'M', partner: 1 }]);
});

test('uses a bounded marriage date without adding dates to the marriage row', () => {
  const { family, notes } = imported(gedcom([holder, spouse, marriage + '\n2 DATE FEB 1890'].join('\n')), aliveIn1950('@B@'));
  expect(family.marriages).toEqual([{ spouse: 1, sex: 'F' }]);
  expect(notes.join(' ')).toMatch(/does not keep them/i);
});

test('reads a child link from the person record when it names a family with a parent', () => {
  const { family } = imported(gedcom([
    holder, child + '\n1 FAMC @F@\n2 PEDI birth', '0 @F@ FAM\n1 HUSB @A@',
  ].join('\n')), aliveIn1950('@C@'));
  expect(family.children).toEqual([{ child: 1, parent: 'first-holder', eligible: '' }]);
});

test.each([
  ['29 FEB 1900', 'invalid_date'],
  ['BET 1901 AND 1900', 'invalid_date'],
  ['@#DJULIAN@ 1 JAN 1900', 'invalid_date'],
])('refuses date %s as %s', (date, code) => {
  expect(parseGedcom(gedcom(person('A', '1 DEAT\n2 DATE ' + date)))).toMatchObject({
    refused: [{ code, line: 7, reason: expect.any(String) }],
  });
});

test.each([
  ['invalid_gedcom', holder + '\n4 DATE 1900', 8],
  ['invalid_gedcom', holder + '\n1 NOTE A note\n2 FAMS @MISSING@', 9],
  ['unsupported_version', holder, 3, '5.5'],
  ['duplicate_record', holder + '\n' + child.replace('@C@', '@A@'), 8],
  ['invalid_name', '0 @A@ INDI\n1 DEAT\n2 DATE 1900', 4],
  ['missing_holder', child, 4],
  ['missing_alive_date', holder + '\n' + person('B', '1 EVEN\n2 TYPE Known alive'), 10],
  ['missing_alive_date', holder + '\n' + person('B', '1 EVEN\n2 TYPE Known alive\n2 DATE 1870'), 12],
  ['missing_alive_date', holder + '\n' + person('B', '1 EVEN\n2 TYPE Known alive\n2 DATE ABT 1870'), 12],
  ['conflicting_dates', person('A', '1 BIRT\n2 DATE 1901\n1 DEAT\n2 DATE 1900'), 9],
  ['unsupported_adoption', holder + '\n1 ADOP', 8],
  ['unsupported_adoption', [holder, child + '\n1 FAMC @F@\n2 PEDI adopted', '0 @F@ FAM\n1 HUSB @A@'].join('\n'), 13],
  ['unsupported_child_link', [holder, child + '\n1 FAMC @F@\n2 PEDI step', '0 @F@ FAM\n1 HUSB @A@'].join('\n'), 13],
  ['unsupported_child_link', [holder, child, '0 @F@ FAM\n1 HUSB @A@\n1 CHIL @C@\n2 _FREL Step'].join('\n'), 15],
  ['unsupported_will', holder + '\n1 WILL', 8],
  ['unsupported_will', holder + '\n1 EVEN\n2 TYPE Last will and testament', 9],
  ['missing_reference', [holder, marriage].join('\n'), 10],
  ['missing_reference', holder + '\n1 FAMS @MISSING@', 8],
  ['missing_reference', [holder, child, '0 @F@ FAM\n1 HUSB @A@\n1 CHIL @MISSING@'].join('\n'), 14],
  ['missing_reference', holder + '\n1 SOUR @MISSING@', 8],
  ['multiple_child_families', [holder, child, '0 @F@ FAM\n1 HUSB @A@\n1 CHIL @C@', '0 @G@ FAM\n1 HUSB @A@\n1 CHIL @C@'].join('\n'), 17],
  ['invalid_relationship', [holder, child + '\n1 FAMS @F@', '0 @F@ FAM\n1 HUSB @A@\n1 CHIL @C@'].join('\n'), 12],
  ['invalid_relationship', [holder, child, '0 @F@ FAM\n1 HUSB @A@\n1 CHIL @C@', '0 @G@ FAM\n1 HUSB @C@\n1 CHIL @A@'].join('\n'), 14],
  ['unsupported_divorce', [holder, spouse, marriage + '\n1 DIV\n2 DATE 1899'].join('\n'), 17],
  ['unsupported_marriage', [holder, spouse, marriage + '\n2 DATE 1901'].join('\n'), 17],
  ['unrecorded_marriage', [holder, spouse, marriage.replace('\n1 MARR', '')].join('\n'), 15],
  ['overlapping_marriages', [
    holder, spouse, person('C', '1 SEX F\n1 BIRT\n2 DATE 1 JAN 1870'), marriage,
    '0 @G@ FAM\n1 HUSB @A@\n1 WIFE @C@\n1 MARR',
  ].join('\n'), 25],
  ['unsupported_record', holder + '\n1 _UNKNOWN', 8],
  ['unsupported_record', holder + '\n1 ALIA @B@', 8],
  ['unsupported_record', holder + '\n1 NO MARR', 8],
  ['unsupported_record', [holder, spouse, marriage, '1 MARS'].join('\n'), 17],
  ['unsupported_will', holder + '\n1 PROB\n2 DATE 1900', 8],
  ['unsupported_will', holder + '\n1 FACT Disinherited', 8],
  ['unsupported_divorce', holder + '\n1 EVEN\n2 TYPE Divorce', 9],
  ['unsupported_divorce', [holder, spouse, marriage, '1 EVEN\n2 TYPE Annulment'].join('\n'), 18],
  ['unsupported_adoption', holder + '\n1 FACT\n2 TYPE Adopted', 9],
  ['conflicting_dates', person('A', '1 EVEN\n2 TYPE Known alive\n2 DATE 1 JAN 1901\n1 DEAT\n2 DATE BEF 1900'), 10],
] as const)('refuses %s on the line with the problem (case %#)', (code, body, line, version?) => {
  const result = parseGedcom(gedcom(body, version));
  expect(result).toMatchObject({ refused: expect.arrayContaining([{ code, line, reason: expect.any(String) }]) });
  if ('refused' in result) for (const { reason } of result.refused) expect(reason).not.toMatch(/[–—‘’“”]/);
});

test('parses or refuses 200 seeded line shuffles without throwing', () => {
  const lines = reed.trimEnd().split('\n');
  let seed = 71;
  for (let round = 0; round < 200; round++) {
    const shuffled = [...lines];
    for (let i = shuffled.length - 1; i > 0; i--) {
      seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0;
      const j = seed % (i + 1);
      [shuffled[i], shuffled[j]] = [shuffled[j], shuffled[i]];
    }
    const result = parseGedcom(shuffled.join('\n'));
    if ('refused' in result) expect(result.refused.length).toBeGreaterThan(0);
    else expect(result.questions[0].kind).toBe('first_holder');
  }
});

// A date the file gives only approximately, or with one open side, is never narrowed to a guess.
test.each(['ABT 1904', 'EST 1904', 'CAL 1904', 'AFT 1904', 'BEF 1904', 'FROM 1904', 'TO 1904', ''])(
  'an heir death given as %j comes through with a blank date, which the form asks for', (date) => {
    const source = gedcom([holder, person('B', '1 DEAT' + (date ? '\n2 DATE ' + date : ''))].join('\n'));
    const { draft, missing } = parsed(source);
    expect(draft.knownAlivePersonIds).toEqual([]);
    expect(missing).toContain(`When Test B died.${date ? ` The file says ${date}.` : ''} Enter it in the form.`);
    expect(imported(source).family.heirs).toEqual([{ name: 'Test B', evidence: 'died', day: '' }]);
  });

test('a burial with no death line shows a death with no date', () => {
  const source = gedcom([holder, person('B', '1 BURI\n2 DATE 3 MAR 1950\n2 PLAC Somewhere')].join('\n'));
  expect(parsed(source).missing).toContain('When Test B died. Enter it in the form.');
  expect(imported(source).family.heirs).toEqual([{ name: 'Test B', evidence: 'died', day: '' }]);
  // With a death line, the burial is left out and the death date is used.
  const dated = gedcom([holder, person('B', '1 DEAT\n2 DATE 1 MAR 1950\n1 BURI\n2 DATE 3 MAR 1950')].join('\n'));
  expect(imported(dated).family.heirs).toEqual([{ name: 'Test B', evidence: 'died', day: '1950-03-01' }]);
});

test('a first holder with no death date can be chosen, and the form asks for the date', () => {
  const source = gedcom([person('A', '1 DEAT\n2 DATE ABT 1900'), person('D', '1 DEAT\n2 DATE 1904'), child,
    '0 @F@ FAM\n1 HUSB @A@\n1 CHIL @C@'].join('\n'));
  const { questions } = parsed(source);
  // Dated deaths come first.
  expect(questions[0]).toMatchObject({ candidates: [
    { name: 'Test D', died: '1904-01-01 to 1904-12-31' }, { name: 'Test A', died: 'ABT 1900' },
  ] });
  // A child with a recorded birth might have been born after a death with no date.
  expect(refusedAfterHolder(source, aliveIn1950('@C@'))).toMatchObject({ code: 'born_after_death', record: '0 @C@ INDI',
    reason: "The file does not give Test A's death as a date or range, so Test C may have been born after Test A died. "
      + 'The family form cannot keep birth dates, so it cannot work out that share.' });
  // With no birth to check, it imports with the death left for the form.
  const unborn = source.replace('1 BIRT\n2 DATE 1 JAN 1890\n', '');
  expect(unborn).not.toBe(source);
  const { family } = imported(unborn, aliveIn1950('@C@'));
  expect(family.death).toBe('');
  expect(family.children).toEqual([{ child: 2, parent: 'first-holder', eligible: '' }]);
});

test('a spouse or parent birth is not checked against a death with no date, a child birth is', () => {
  const late = person('B', '1 SEX F\n1 BIRT\n2 DATE 1 JAN 1870\n1 DEAT\n2 DATE ABT 1950');
  expect(imported(gedcom([holder, late, marriage].join('\n'))).family.heirs)
    .toEqual([{ name: 'Test B', evidence: 'died', day: '' }]);
  const son = person('C', '1 BIRT\n2 DATE 1 JAN 1890\n1 DEAT Y');
  const grandson = person('G', '1 BIRT\n2 DATE 1 JAN 1930');
  const source = gedcom([holder, son, grandson, '0 @F1@ FAM\n1 HUSB @A@\n1 CHIL @C@', '0 @F2@ FAM\n1 HUSB @C@\n1 CHIL @G@'].join('\n'));
  expect(refusedAfterHolder(source, aliveIn1950('@G@'))).toMatchObject({ code: 'born_after_death', record: '0 @G@ INDI',
    reason: expect.stringMatching(/^The file does not give Test C's death as a date or range, so Test G may have been born/) });
});

test.each([
  ['ABT 1890', true], ['EST 1890', true], ['CAL 1890', true], ['AFT 1880', true], ['FROM 1880', true],
  ['BEF 1890', false], ['TO 1890', false], ['BET 1880 AND 1890', false],
])("a child's birth given as %s stops the import: %s", (date, stops) => {
  const source = gedcom([holder, person('C', '1 BIRT\n2 DATE ' + date), '0 @F@ FAM\n1 HUSB @A@\n1 CHIL @C@'].join('\n'));
  const result = completeGedcomFamily(parsed(source).draft, aliveIn1950('@C@'));
  if (!stops) {
    expect(result).toHaveProperty('family');
    return;
  }
  expect(result).toMatchObject({ refused: [{ code: 'born_after_death',
    reason: expect.stringMatching(/^The file gives no last possible day for Test C's birth, so Test C may have been born after Test A died\./) }] });
});

test("an approximate birth of a child who died before the parent doesn't stop the import", () => {
  const source = gedcom([holder, person('C', '1 BIRT\n2 DATE ABT 1880\n1 DEAT\n2 DATE 1 JAN 1899'),
    '0 @F@ FAM\n1 HUSB @A@\n1 CHIL @C@'].join('\n'));
  expect(imported(source).family.heirs).toEqual([{ name: 'Test C', evidence: 'died', day: '1899-01-01' }]);
});

test('an approximate marriage date counts as no date, and a dated one before the death is kept', () => {
  const { family, notes } = imported(gedcom([holder, spouse, marriage + '\n2 DATE ABT 1890'].join('\n')), aliveIn1950('@B@'));
  expect(family.marriages).toEqual([{ spouse: 1, sex: 'F' }]);
  expect(notes).toContain('Marriage dates with no last possible day were not used.');
  // A marriage before a date still shows the spouse was born before the holder died.
  const late = person('A', '1 DEAT\n2 DATE 1 JAN 2010');
  const spouseRange = person('B', '1 SEX F\n1 BIRT\n2 DATE BET 1970 AND 2010');
  expect(imported(gedcom([late, spouseRange, '0 @F@ FAM\n1 HUSB @A@\n1 WIFE @B@\n1 MARR\n2 DATE BEF 2000'].join('\n')),
    { ...answers, known_alive: { '@B@': '2011-01-01' } }).family.marriages).toEqual([{ spouse: 1, sex: 'F' }]);
});

// The kinds of lines family tree programs add that no share turns on (test inputs, not records).
test('leaves out lines no share turns on and names them in the notes', () => {
  const source = [
    '0 HEAD', '1 GEDC', '2 VERS 5.5.1', '1 _TREE Test tree',
    '0 @A@ INDI', '1 NAME Test /A/', '1 _UID 1234', '1 OCCU Farmer', '1 RESI', '2 PLAC Somewhere', '1 CHR', '2 DATE 1840',
    '1 CENS', '2 DATE 1880', '1 EVEN', '2 TYPE Military service', '1 DEAT', '2 DATE 1 JAN 1900', '1 BURI', '2 DATE 3 JAN 1900',
    '1 FAMS @F@',
    '0 @B@ INDI', '1 NAME Test /B/', '1 SEX F', '1 FACT Teacher', '1 FAMS @F@', '1 EVEN', '2 TYPE Known alive', '2 DATE 1 JAN 1950',
    '0 @F@ FAM', '1 HUSB @A@', '1 WIFE @B@', '1 ENGA', '2 DATE 1868', '1 MARR', '2 TYPE Civil', '1 _UID 5678',
    '0 @T1@ _MTTAG', '1 NAME A program tag',
    '0 TRLR', '',
  ].join('\n');
  const { family, notes } = imported(source);
  expect(family.heirs).toEqual([{ name: 'Test B', evidence: 'alive', day: '1950-01-01' }]);
  expect(family.marriages).toEqual([{ spouse: 1, sex: 'F' }]);
  expect(notes).toContain('Lines no share turns on were left out: CENS, CHR, ENGA, EVEN, FACT, OCCU, RESI, _MTTAG, _UID.');
});

test('stops before any question on a file with more people, marriages or child links than a family can hold', () => {
  const crowd = Array.from({ length: 101 }, (_, index) => person('P' + index, '1 EVEN\n2 TYPE Known alive\n2 DATE 1 JAN 1950'));
  expect(parseGedcom(gedcom([holder, ...crowd.slice(0, 100)].join('\n')))).toHaveProperty('draft');
  expect(parseGedcom(gedcom([holder, ...crowd].join('\n')))).toEqual({ refused: [{ code: 'too_large',
    reason: 'A family can have at most 100 heirs, 50 marriages and 200 child links.' }] });
});

test('a refusal shows the file line it is about', () => {
  expect(refusalText({ code: 'invalid_date', reason: 'Bad.', line: 7 })).toBe('Line 7: Bad.');
  expect(refusalText({ code: 'too_large', reason: 'Too big.' })).toBe('Too big.');
});

test('parses or refuses 500 seeded edits of the sample without throwing', () => {
  let seed = 7;
  const random = (limit: number) => (seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0) % limit;
  const pieces = ['@', ' ', '\n', '0', '1', '2', '3', 'ABT ', 'BEF ', 'BET ', ' AND ', 'FAMC @F1@', 'DEAT', 'DATE ', '\r', '﻿', '/'];
  for (let round = 0; round < 500; round++) {
    let text = reed;
    for (let edit = 0; edit <= random(4); edit++) {
      const at = random(text.length);
      text = random(3) === 0 ? text.slice(0, at) + text.slice(at + 1 + random(20))
        : text.slice(0, at) + pieces[random(pieces.length)] + text.slice(at);
    }
    const result = parseGedcom(text);
    if ('refused' in result) {
      expect(result.refused[0].reason).toEqual(expect.any(String));
      continue;
    }
    // A file that parses also completes or refuses in words, whatever is chosen.
    const first = result.draft.holderCandidateIds[0];
    if (!first) continue;
    const done = completeGedcomFamily(result.draft, { ...answers, first_holder: first,
      known_alive: Object.fromEntries(result.draft.knownAlivePersonIds.map((id) => [id, '1950-01-01'])) });
    expect('family' in done || done.refused[0].reason.length > 0).toBe(true);
  }
});

// Found by a second-model review: each of these once imported a family the engine would settle wrongly.
test.each([
  ['a marriage that must begin after the holder died', [holder, spouse, marriage + '\n2 DATE AFT 1 JAN 2001'], 'unsupported_marriage'],
  ['a marriage dated in the last year a date can name', [holder, spouse, marriage + '\n2 DATE BET 1 JAN 9999 AND 31 DEC 9999'],
    'unsupported_marriage'],
  ['a marriage whose type says it was annulled', [holder, spouse, marriage + '\n2 DATE 1 JAN 1890\n2 TYPE Annulled in 1895'],
    'unsupported_divorce'],
  ['a will hidden in a left-out property line', [holder + '\n1 PROP Blackacre\n2 TYPE Testamentary devise'], 'unsupported_will'],
  ['a christening that names a family the person is a child in',
    [holder, child + '\n1 CHR\n2 FAMC @F@', '0 @F@ FAM\n1 HUSB @A@'], 'unsupported_record'],
  ['a stillbirth recorded as an LDS status', [holder, child + '\n1 BAPL\n2 STAT STILLBORN'], 'unsupported_record'],
  ['a stillbirth recorded under the age at death', [holder, person('C', '1 DEAT\n2 DATE 1 JAN 2001\n2 AGE 0d\n3 PHRASE Stillborn')],
    'stillborn'],
  ['a stillbirth recorded as a birth type', [holder, person('C', '1 BIRT\n2 TYPE Stillborn')], 'stillborn'],
  ['an LDS ordinance, which can carry a stillbirth', [holder, child + '\n1 SLGC\n2 DATE 1950'], 'unsupported_record'],
  ['a known-alive day at the last day a date can name', [holder, person('B', '1 EVEN\n2 TYPE Known alive\n2 DATE AFT 30 DEC 9999')],
    'missing_alive_date'],
])('refuses %s', (_, body, code) => {
  expect(parseGedcom(gedcom(body.join('\n'), '7.0'))).toMatchObject({ refused: [{ code }] });
});

test('a spouse born after every day an open death could be stops the import', () => {
  const early = person('A', '1 DEAT\n2 DATE BEF 1 JAN 2000');
  const late = person('B', '1 SEX F\n1 BIRT\n2 DATE 1 JAN 2001');
  expect(refusedAfterHolder(gedcom([early, late, marriage].join('\n')), { ...answers, known_alive: { '@B@': '2020-01-01' } }))
    .toMatchObject({ code: 'born_after_death', reason: 'Test B may have been born after Test A died. '
      + 'The family form cannot keep birth dates, so it cannot work out that share.' });
});

test('a child born no later than the year the holder died may have been born after the death', () => {
  const late = person('C', '1 BIRT\n2 DATE BEF 2000');
  const holder2000 = person('A', '1 DEAT\n2 DATE 1 JAN 2000');
  expect(refusedAfterHolder(gedcom([holder2000, late, '0 @F@ FAM\n1 HUSB @A@\n1 CHIL @C@'].join('\n'), '7.0'),
    { ...answers, known_alive: { '@C@': '2020-01-01' } })).toMatchObject({ code: 'born_after_death', record: '0 @C@ INDI' });
});

test('a 5.5.1 death before a day stops when the person was known alive on that day', () => {
  // Before 1 June ends on 31 May in 5.5.1, so June 1 alive contradicts it; no exact day is guessed.
  const source = gedcom(person('A', '1 EVEN\n2 TYPE Known alive\n2 DATE 1 JUN 1920\n1 DEAT\n2 DATE BEF 1 JUN 1920'));
  expect(parseGedcom(source)).toMatchObject({ refused: [{ code: 'conflicting_dates', line: 10 }] });
  // Known alive in May leaves a range that both readings allow.
  expect(imported(source.replace('1 JUN 1920\n1 DEAT', '1 MAY 1920\n1 DEAT')).family.death).toBe('1920-05-01 to 1920-06-01');
});

test('a deeply nested line refuses or parses without throwing', () => {
  const deep = Array.from({ length: 20_000 }, (_, index) => `${index + 2} _X x`).join('\n');
  expect(() => parseGedcom(gedcom(holder + '\n1 NOTE x\n' + deep))).not.toThrow();
});


// The form keeps no marriage dates, so a marriage that began after every day a death could be must
// stop here: entered later with a date inside that range, the spouse would read as married at it.
test.each([
  ['an open death with a last possible day', '1 DEAT\n2 DATE BEF 1 JAN 2000', '1 JAN 2001'],
  ['a death range', '1 DEAT\n2 DATE BET 1998 AND 1999', '1 JAN 2001'],
  ['an open death, against a marriage with no last possible day', '1 DEAT\n2 DATE BEF 1 JAN 2000', 'AFT 1 JAN 2001'],
])('stops on a marriage that began after %s', (_, death, married) => {
  const source = gedcom([person('A', death), spouse, `${marriage}\n2 DATE ${married}`].join('\n'));
  expect(parseGedcom(source)).toMatchObject({ refused: [{ code: 'unsupported_marriage', line: 17,
    reason: 'The family form cannot show when this marriage was in effect.' }] });
});

test('a marriage an open death could follow still imports, with the date left for the form', () => {
  // BEF 1 JAN 2000 could be any day up to 1 January 2000, so a 1990 marriage could come first.
  const { family } = imported(gedcom([person('A', '1 DEAT\n2 DATE BEF 1 JAN 2000'), spouse,
    `${marriage}\n2 DATE 1 JAN 1990`].join('\n')), aliveIn1950('@B@'));
  expect(family.death).toBe('');
  expect(family.marriages).toEqual([{ spouse: 1, sex: 'F' }]);
  // A death with no last possible day says nothing about when a marriage began.
  expect(imported(gedcom([person('A', '1 DEAT\n2 DATE ABT 2000'), spouse, `${marriage}\n2 DATE 1 JAN 2001`].join('\n')),
    aliveIn1950('@B@')).family.marriages).toEqual([{ spouse: 1, sex: 'F' }]);
});

// The form asks for a death the file gives no date or range for, and the import keeps no marriage
// or birth dates. Found by a second-model review: with DEAT Y and MARR DATE 1 JAN 2021, or MARR DATE BEF 1
// JAN 2023 and a spouse born in 2021, a 2020 death entered in the form gave the spouse and the
// child 1/2 each, where the child takes it all. The review says so for each married person.
const marriageNote = (name: string) => 'The import keeps no marriage or birth dates. '
  + `The death you enter for ${name} must come after each of their marriages and after each spouse was born. `
  + "If it doesn't, take that marriage out of the form.";

test.each([
  ['a marriage dated after the death entered', '1 DEAT Y', spouse, '\n2 DATE 1 JAN 2021'],
  ['a spouse born after the death entered', '1 DEAT Y', person('B', '1 SEX F\n1 BIRT\n2 DATE 1 JAN 2021'),
    '\n2 DATE BEF 1 JAN 2023'],
  ['a death line with no date', '1 DEAT', spouse, '\n2 DATE 1 JAN 2021'],
  ['an approximate death', '1 DEAT\n2 DATE ABT 2000', spouse, '\n2 DATE 1 JAN 2001'],
  ['a marriage with no date', '1 DEAT Y', spouse, ''],
])('the review says a death the form asks for must follow each marriage: %s', (_, death, wife, date) => {
  const source = gedcom([person('A', death), wife, person('C', ''), `${marriage}${date}\n1 CHIL @C@`].join('\n'));
  expect(parsed(source).missing.filter((line) => line.startsWith('The import keeps no marriage'))).toEqual([marriageNote('Test A')]);
  // The file still imports, as before.
  const { family } = imported(source, { ...answers, known_alive: { '@B@': '2025-01-01', '@C@': '2025-01-01' } });
  expect(family.death).toBe('');
  expect(family.marriages).toEqual([{ spouse: 1, sex: 'F' }]);
});

test('the review adds no marriage note for dated deaths, an unmarried open death or the sample', () => {
  const noted = (text: string) => parsed(text).missing.filter((line) => line.startsWith('The import keeps no marriage'));
  expect(noted(gedcom([holder, spouse, `${marriage}\n2 DATE 1 JAN 1890`].join('\n')))).toEqual([]);
  expect(noted(gedcom([holder, person('B', '1 DEAT Y')].join('\n')))).toEqual([]);
  expect(parsed(reed).missing).toEqual([
    'Who first held the land, its name and their share. Answer below.',
    'Whether each child can inherit from each parent. The form asks.',
    'Any choice a widow made about her share. The form asks when the law needs it.',
  ]);
});

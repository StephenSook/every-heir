import type { Heir } from './court-example';
import { openedMarriages, savedMarriages, type MarriageRow } from './marriages';
import { worksheetStates } from '../engine/state-names';
import { birthSpan, mapStatePeople, type LandChoice, type StateFields } from './state-family-fields';

const fileFormat = 'every-heir-family';
const fileVersion = 1;
export const firstHolder = 'first-holder';
export const familyFieldLimits = { name: 100, share: 45, death: 24 } as const;
export const deathDateMessage = 'Enter the death date as YYYY-MM-DD, or join two dates with "to".';
export const shareMessage = 'Enter the share as a fraction, such as 1/1.';

export type FamilyFileValues = {
  holder: string;
  tract: string;
  share: string;
  death: string;
  // died_to is the last day a death could have been, when the record gives a range; absent, the
  // death date is exact.
  heirs: (Pick<Heir, 'name' | 'evidence' | 'day'> & { died_to?: string })[];
  // Links use heir row numbers, starting at 1, within this file.
  // partner is who the spouse married, when it isn't the first holder. A file without it is a
  // marriage to the first holder, as every file before 2026-12-04 is.
  marriages: { spouse: number; sex: '' | 'F' | 'M'; partner?: number }[];
  children: { child: number | typeof firstHolder; parent: number | typeof firstHolder; eligible: '' | 'yes' | 'no' }[];
  electionAnswer: '' | 'child_part' | 'dower' | 'none';
  // The heir row numbers of the widows the answer was given for. A file without it, as every file
  // before 2026-12-04 is, opens with no answer, so nobody's answer passes to another widow.
  electionFor?: number[];
  stateLand?: StateFields<number>;
};

export type ChildLink = { id: string; child: string; parent: string; eligible: FamilyFileValues['children'][number]['eligible'] };
type FamilyFormValues = Pick<FamilyFileValues, 'holder' | 'tract' | 'share' | 'death'> & {
  heirs: Heir[];
  marriages: MarriageRow[];
  children: ChildLink[];
  election: { answer: FamilyFileValues['electionAnswer']; widows: string[] };
  stateLand?: StateFields<string>;
};

export function saveFamilyValues({ heirs, marriages, children, election, stateLand, ...fields }: FamilyFormValues): FamilyFileValues {
  const heirNumbers = new Map(heirs.map(({ id }, index) => [id, index + 1]));
  const heirNumber = (id: string) => heirNumbers.get(id) ?? 0;
  const childLinkPerson = (id: string) => id === firstHolder ? firstHolder : heirNumber(id);
  return {
    ...fields,
    heirs: heirs.map(savedHeir),
    marriages: savedMarriages(marriages, firstHolder, heirNumber),
    children: children.map(({ child, parent, eligible }) => ({
      child: childLinkPerson(child), parent: childLinkPerson(parent), eligible,
    })),
    electionAnswer: election.answer,
    ...(election.answer ? { electionFor: election.widows.map(heirNumber) } : {}),
    ...(stateLand ? { stateLand: mapStatePeople(stateLand, (id) => id === firstHolder ? 0 : heirNumbers.get(id)) } : {}),
  };
}

export function openFamilyValues(
  { heirs, marriages, children, electionAnswer, electionFor, stateLand, ...fields }: FamilyFileValues,
  newId: () => string,
): FamilyFormValues {
  const openedHeirs = heirs.map((heir) => openedHeir(heir, newId()));
  const heirId = (number: number) => openedHeirs[number - 1].id;
  const childLinkPerson = (person: number | typeof firstHolder) => person === firstHolder ? firstHolder : heirId(person);
  return {
    ...fields,
    heirs: openedHeirs,
    marriages: openedMarriages(marriages, firstHolder, heirId, newId),
    children: children.map(({ child, parent, eligible }) => ({
      id: newId(), child: childLinkPerson(child), parent: childLinkPerson(parent), eligible,
    })),
    // A file that names no widows opens with no answer.
    election: { answer: electionFor ? electionAnswer : '', widows: electionFor?.map(heirId).sort() ?? [] },
    ...(stateLand ? { stateLand: mapStatePeople(stateLand, (id) => id === 0 ? firstHolder : heirId(id)) } : {}),
  };
}

// Ids for a family opened from a file or a link, from the order of its rows. The same file or link
// gives the same ids every time it opens, so deaths that tie on date and name settle in the same
// order (deaths.cypher), and the shares come out the same.
export function openedIds() {
  let next = 0;
  return () => `opened-${String(++next).padStart(4, '0')}`;
}

// An heir row as the file stores it, and back. A death range from the record is kept as died_to.
export function savedHeir({ name, evidence, day, dayTo }: Heir): FamilyFileValues['heirs'][number] {
  return { name, evidence, day, ...(dayTo ? { died_to: dayTo } : {}) };
}

export function openedHeir({ died_to, ...heir }: FamilyFileValues['heirs'][number], id: string): Heir {
  return { ...heir, id, ...(died_to ? { dayTo: died_to } : {}) };
}

export function deathSpan(value: string): [string, string] | undefined {
  const match = /^(\d{4}-\d{2}-\d{2})(?:\s+to\s+(\d{4}-\d{2}-\d{2}))?$/.exec(value.trim());
  return match ? [match[1], match[2] ?? match[1]] : undefined;
}

export function shareParts(value: string) {
  return /^(\d+)\s*\/\s*(\d+)$/.exec(value.trim());
}

export function isDate(value: unknown): value is string {
  if (typeof value !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(value) || value.startsWith('0000-')) return false;
  const date = new Date(value);
  return Number.isFinite(date.valueOf()) && date.toISOString().slice(0, 10) === value;
}

function readText(value: unknown, label: string, limit: number) {
  if (typeof value !== 'string' || !value.trim() || /[\r\n]/.test(value)) {
    throw new Error(`${label} needs one line of text.`);
  }
  if (value.length > limit) throw new Error(`${label} is longer than ${limit} characters.`);
  return value;
}

function readChoice<const Choice extends string>(value: unknown, choices: readonly Choice[], message: string) {
  const choice = choices.find((choice) => choice === value);
  if (choice === undefined) throw new Error(message);
  return choice;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

function readRow(value: unknown, label: string) {
  if (!isRecord(value)) throw new Error(`${label} has an invalid row.`);
  return value;
}

function readList(value: unknown, label: string): unknown[] {
  if (!Array.isArray(value)) throw new Error(`${label} must be a list.`);
  return value;
}

function checkedFields<T extends object>(record: Record<string, unknown>, fields: T, label: string): T {
  if (Object.keys(record).some((key) => !Object.hasOwn(fields, key))) throw new Error(`${label} has an extra field.`);
  return fields;
}

function readHeirNumber(value: unknown, count: number, message: string) {
  if (typeof value !== 'number' || !Number.isInteger(value) || value < 1 || value > count) throw new Error(message);
  return value;
}

function readStateLand(value: unknown, heirCount: number): StateFields<number> {
  const label = 'State land';
  const fields = readRow(value, label);
  const person = (id: unknown) => id === 0 ? 0 : readHeirNumber(id, heirCount, 'Choose a person listed in this family.');
  function onePerPerson<T extends { person: number }>(rows: T[]) {
    if (new Set(rows.map((row) => row.person)).size !== rows.length) throw new Error('Give one answer per person.');
    return rows;
  }
  function land(row: Record<string, unknown>): LandChoice<number> {
    const state = readChoice(row.state, worksheetStates, 'This state is not available for the worksheet.');
    const homestead = onePerPerson(readList(row.homestead, 'Homestead answers').map((value) => {
      const answer = readRow(value, 'Homestead answer');
      if (typeof answer.answer !== 'boolean') throw new Error('Use yes or no for a recorded homestead answer.');
      return checkedFields(answer, { person: person(answer.person), answer: answer.answer }, 'Homestead answer');
    }));
    if (state !== 'FL' && homestead.length) throw new Error('Homestead answers apply to Florida land.');
    return { state, homestead };
  }
  const primary = readRow(fields.primary, 'First tract');
  const extra = readList(fields.extra, 'Other tracts').map((value) => {
    const row = readRow(value, 'Other tract');
    const name = readText(row.name, 'Tract name', familyFieldLimits.name);
    const share = readText(row.share, 'First holder share', familyFieldLimits.share);
    if (!shareParts(share)) throw new Error(shareMessage);
    return checkedFields(row, { ...land(row), name, share, holder: person(row.holder) }, 'Other tract');
  });
  const people = onePerPerson(readList(fields.people, 'Birth dates and lists of children').map((value) => {
    const row = readRow(value, 'Birth date and list of children');
    const { born } = row;
    if (born !== undefined && (typeof born !== 'string' || !birthSpan(born).every(isDate))) {
      throw new Error('Enter a birth year or a date in YYYY-MM-DD.');
    }
    // Each yes or no answer a person can carry: a complete list, then the estate record answers.
    const answers = (['complete', 'rights', 'parents', 'survival'] as const).flatMap((key) => {
      if (row[key] === undefined) return [];
      if (typeof row[key] !== 'boolean') throw new Error('Use yes or no for each answer.');
      return [[key, row[key]]];
    });
    return checkedFields(row, { person: person(row.person), ...(born === undefined ? {} : { born }),
      ...Object.fromEntries(answers) }, 'Birth date and list of children');
  }));
  return checkedFields(fields, { primary: checkedFields(primary, land(primary), 'First tract'), extra, people }, label);
}

function readFamilyValues(values: Record<string, unknown>): FamilyFileValues {
  const holder = readText(values.holder, 'First holder', familyFieldLimits.name);
  const tract = readText(values.tract, 'Tract name', familyFieldLimits.name);
  const share = readText(values.share, 'First holder share', familyFieldLimits.share);
  if (!shareParts(share)) throw new Error(shareMessage);
  const death = readText(values.death, 'Date of death or range', familyFieldLimits.death);
  const span = deathSpan(death);
  if (!span || !span.every(isDate)) throw new Error(deathDateMessage);
  if (span[0] > span[1]) throw new Error('The death range must start with the earlier date.');

  const heirs = readList(values.heirs, 'Heirs').map((value, index) => {
    const label = `Heir ${index + 1}`;
    const row = readRow(value, label);
    const name = readText(row.name, `${label} name`, familyFieldLimits.name);
    const evidence = readChoice(row.evidence, ['alive', 'died'], `${label} needs survival evidence.`);
    const { day } = row;
    if (day === undefined || day === '') throw new Error(`${label} has no evidence date.`);
    if (!isDate(day)) throw new Error(`${label} needs a valid evidence date in YYYY-MM-DD.`);
    if (row.died_to === undefined) return checkedFields(row, { name, evidence, day }, label);
    const diedTo = row.died_to;
    if (evidence !== 'died') throw new Error(`${label} has a died_to date, but only an heir who died can have one.`);
    if (!isDate(diedTo)) throw new Error(`${label} needs died_to as a valid date in YYYY-MM-DD.`);
    if (diedTo < day) throw new Error(`${label}'s death range must start with the earlier date.`);
    return checkedFields(row, { name, evidence, day, died_to: diedTo }, label);
  });
  const marriages = readList(values.marriages, 'Marriages').map((value, index) => {
    const label = `Marriage ${index + 1}`;
    const row = readRow(value, label);
    const spouse = readHeirNumber(row.spouse, heirs.length, `${label} needs a spouse from the heir list.`);
    const sex = readChoice(row.sex, ['F', 'M'], `${label} needs the spouse's sex.`);
    if (row.partner === undefined) return checkedFields(row, { spouse, sex }, label);
    const partner = readHeirNumber(row.partner, heirs.length, `${label} needs a partner from the heir list.`);
    if (partner === spouse) throw new Error(`${label} needs two different people.`);
    return checkedFields(row, { spouse, sex, partner }, label);
  });
  const children = readList(values.children, 'Child links').map((value, index) => {
    const label = `Child link ${index + 1}`;
    const row = readRow(value, label);
    const child: number | typeof firstHolder = row.child === firstHolder ? firstHolder
      : readHeirNumber(row.child, heirs.length, `${label} needs a child from the heir list.`);
    const parent: number | typeof firstHolder = row.parent === firstHolder ? firstHolder
      : readHeirNumber(row.parent, heirs.length, `${label} needs a parent from the family.`);
    const eligible = readChoice(row.eligible, ['', 'yes', 'no'], `${label} has an invalid eligibility answer.`);
    return checkedFields(row, { child, parent, eligible }, label);
  });
  const electionAnswer = readChoice(values.electionAnswer, ['', 'child_part', 'dower', 'none'],
    "The widow's election answer is invalid.");
  const fields = { holder, tract, share, death, heirs, marriages, children, electionAnswer,
    ...(values.stateLand === undefined ? {} : { stateLand: readStateLand(values.stateLand, heirs.length) }) };
  if (values.electionFor === undefined) return checkedFields(values, fields, 'This family file');
  const electionFor = readList(values.electionFor, 'The election widows').map((value) =>
    readHeirNumber(value, heirs.length, 'The election names a widow outside the heir list.'));
  if (!electionAnswer) throw new Error('The election names its widows but has no answer.');
  if (!electionFor.length || new Set(electionFor).size !== electionFor.length) {
    throw new Error('The election needs each of its widows once.');
  }
  return checkedFields(values, { ...fields, electionFor }, 'This family file');
}

export function parseFamilyFile(text: string): FamilyFileValues {
  let file: unknown;
  try { file = JSON.parse(text); }
  catch { throw new Error('This file is not valid JSON.'); }
  const wrongFormat = 'This file is not an Every Heir family file.';
  if (!isRecord(file)) throw new Error(wrongFormat);
  const { format, version, ...values } = file;
  if (format !== fileFormat) throw new Error(wrongFormat);
  if (version !== fileVersion) throw new Error('This family file version is not supported.');
  return readFamilyValues(values);
}

export function serializeFamilyFile(values: FamilyFileValues): string {
  const checked = readFamilyValues(values);
  return JSON.stringify({ format: fileFormat, version: fileVersion, ...checked }, null, 2) + '\n';
}

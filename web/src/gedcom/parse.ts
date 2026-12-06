import { familyFieldLimits, firstHolder, isDate, serializeFamilyFile, shareParts, type FamilyFileValues } from '../ui/family-file';

const reasons = {
  invalid_gedcom: 'This file has a missing or misplaced GEDCOM line.',
  unsupported_version: 'Use a GEDCOM 5.5.1 or 7.0 file.',
  duplicate_record: 'Two records use the same ID.',
  invalid_name: 'Each person needs a name of 100 characters or fewer.',
  invalid_date: 'This date is invalid or uses a calendar this importer cannot read.',
  unbounded_date: 'This date needs a known first and last possible day.',
  missing_death_date: 'This death has no date.',
  missing_holder: 'Enter a death date for the first land holder.',
  missing_alive_date: 'This person needs an exact day when they were known to be alive.',
  conflicting_dates: 'The dates for this person do not agree.',
  missing_reference: 'This link does not name a record of the right kind in the file.',
  unsupported_adoption: 'This file has an adoption link. Review it before entering the family.',
  unsupported_child_link: 'This file has a step, other parent, or disputed child link that needs review.',
  multiple_child_families: 'This person is a child in more than one family.',
  invalid_relationship: 'This family link conflicts with another link or names the wrong person.',
  holder_is_child: 'The family form cannot keep a parent link for the first land holder.',
  unknown_spouse_sex: 'Enter the spouse sex as F or M.',
  overlapping_marriages: 'The records could put this person in two marriages at the same time.',
  unsupported_divorce: 'The family form cannot keep a divorce or annulment.',
  unsupported_marriage: 'The family form cannot show when this marriage was in effect.',
  unsupported_will: 'This file records a will. The family form cannot use it.',
  unsupported_record: 'This line may hold a fact the family form cannot keep. Review it before importing.',
  invalid_holder: 'Choose a first land holder from the list.',
  invalid_land_name: 'Enter a land name on one line, with 100 characters or fewer.',
  invalid_share: 'Enter a fraction greater than zero and at most one, such as 1/1.',
  alive_before_birth: 'The day known alive cannot be before the first possible birth date.',
  born_after_death: 'This person may have been born after a death they would inherit from. The family form cannot keep birth dates, so it cannot work out that share.',
  born_before_parent: 'This person is recorded as born before their parent.',
  invalid_family_file: 'The completed family could not pass the family file checks.',
};

type Refusal = { code: string; reason: string; line?: number };
type Line = { tag: string; value: string; line: number; children: Line[]; id?: string };
type Span = { from: string; to: string };
type Person = { id: string; record: Line; name: string; sex?: string; born?: Span; alive?: string; died?: Span };
type Marriage = { left: Person; right: Person; event: Line; start?: Span };
type ChildLink = { child: Person; parent: Person; at: Line };

export type GedcomDraft = {
  people: Person[];
  marriages: Marriage[];
  children: ChildLink[];
  // IDs follow the order of the candidate list and the known-alive questions.
  holderCandidateIds: string[];
  knownAlivePersonIds: string[];
};

export type GedcomQuestion = { prompt: string } & (
  | { kind: 'first_holder'; candidates: { name: string; died: string }[] }
  | { kind: 'land_name' }
  | { kind: 'starting_share' }
  | { kind: 'known_alive'; person: string }
);

export type GedcomAnswers = {
  first_holder?: string; // A GEDCOM record ID from holderCandidateIds.
  land_name?: string;
  starting_share?: string;
  known_alive?: Record<string, string>; // Dates keyed by GEDCOM record ID from knownAlivePersonIds.
};

type GedcomResult = { draft: GedcomDraft; questions: GedcomQuestion[]; notes: string[] } | { refused: Refusal[] };
type CompletedGedcom = { family: FamilyFileValues } | { refused: Refusal[] };

class GedcomRefusal extends Error {
  constructor(readonly refusal: Refusal) {
    super(refusal.reason);
  }
}

function refuse(code: keyof typeof reasons, at?: Line | number, reason = reasons[code]): never {
  const line = typeof at === 'number' ? at : at?.line;
  throw new GedcomRefusal({ code, reason, ...(line === undefined ? {} : { line }) });
}

const pointer = /^@[^@\s]+@$/;
const linePattern = /^(\d+)[ \t]+(?:(@[^@\s]+@)[ \t]+)?([A-Z0-9_]+)(?:[ \t](.*))?$/;
const recordParents = new Map([
  ['HEAD', ['']], ['TRLR', ['']], ['INDI', ['']], ['FAM', ['']],
  ['BIRT', ['INDI']], ['DEAT', ['INDI']], ['MARR', ['FAM']],
  ['FAMS', ['INDI']], ['FAMC', ['INDI', 'BIRT', 'CHR', 'ADOP']], ['CHIL', ['FAM']],
  ['HUSB', ['FAM', 'MARR']], ['WIFE', ['FAM', 'MARR']],
]);

function readLines(text: string) {
  const roots: Line[] = [];
  const lines: Line[] = [];
  const stack: Line[] = [];
  const records = new Map<string, Line>();
  for (const [index, raw] of text.replace(/^\uFEFF/, '').split(/\r\n|\n|\r/).entries()) {
    if (!raw.trim()) continue;
    const line = index + 1;
    const match = linePattern.exec(raw);
    if (!match) refuse('invalid_gedcom', line);
    const [, levelText, id, tag, value = ''] = match;
    const level = Number(levelText);
    if (level > stack.length || (id && level !== 0)) refuse('invalid_gedcom', line);
    stack.length = level;
    const parent = stack[level - 1];
    if (tag === 'CONT' || tag === 'CONC') {
      if (!parent || parent.children.length || id) refuse('invalid_gedcom', line);
      parent.value += (tag === 'CONT' ? '\n' : '') + value;
      continue;
    }
    const placements = recordParents.get(tag);
    if (placements && !placements.includes(parent?.tag ?? '')) refuse('invalid_gedcom', line);
    const node = { tag, value, line, children: [], id };
    (parent?.children ?? roots).push(node);
    stack.push(node);
    lines.push(node);
    if (id) {
      if (id === '@VOID@' || records.has(id)) refuse('duplicate_record', node);
      records.set(id, node);
    }
  }
  const head = roots[0];
  const tail = roots.at(-1);
  if (head?.tag !== 'HEAD' || head.id || head.value.trim()) refuse('invalid_gedcom', head ?? 1);
  if (tail?.tag !== 'TRLR' || tail.id || tail.children.length || tail.value.trim()) refuse('invalid_gedcom', tail ?? head);
  const version = single(single(head, 'GEDC'), 'VERS');
  if (!/^(?:5\.5\.1|7\.0(?:\.\d+)?)$/.test(version?.value.trim() ?? '')) {
    refuse('unsupported_version', version ?? head);
  }
  return { roots: roots.slice(1, -1), head, lines, records };
}

function single(parent: Line | undefined, tag: string) {
  const [first, second] = parent?.children.filter((entry) => entry.tag === tag) ?? [];
  if (second) refuse('invalid_gedcom', second);
  return first;
}

const sourceTags = new Set(['SOUR', 'REPO', 'OBJE', 'SUBM', 'SUBN']);
const noteTags = new Set(['NOTE', 'SNOTE']);
const bareMetadata = ['CHAN', 'CREA', 'UID', 'REFN', 'RIN', 'RESN', 'LANG', 'PHRASE', 'SOUR', 'NOTE', 'SNOTE', 'OBJE'];

function checkFields(parent: Line, allowed: string[]) {
  for (const child of parent.children) {
    if (allowed.includes(child.tag) || bareMetadata.includes(child.tag)) continue;
    if (child.tag === 'ADOP' || child.tag === '_ADOP') refuse('unsupported_adoption', child);
    if (['_FREL', '_MREL', '_STEP'].includes(child.tag)) refuse('unsupported_child_link', child);
    if (child.tag === 'DIV' || child.tag === 'DIVF' || child.tag === 'ANUL') refuse('unsupported_divorce', child);
    if (child.tag === 'WILL' || child.tag === '_WILL') refuse('unsupported_will', child);
    refuse('unsupported_record', child);
  }
}

const months = ['JAN', 'FEB', 'MAR', 'APR', 'MAY', 'JUN', 'JUL', 'AUG', 'SEP', 'OCT', 'NOV', 'DEC'];

function endpoint(value: string, at: Line): Span {
  const parts = /^(?:(?:(\d{1,2}) )?([A-Z]{3}) )?(\d{1,4})$/.exec(value);
  if (!parts) refuse('invalid_date', at);
  const [, day, month, year] = parts;
  const y = Number(year);
  const m = month ? months.indexOf(month) + 1 : 1;
  if (!m || !y) refuse('invalid_date', at);
  const prefix = year.padStart(4, '0') + '-' + String(m).padStart(2, '0');
  if (!month) return { from: prefix + '-01', to: year.padStart(4, '0') + '-12-31' };
  const leap = y % 4 === 0 && (y % 100 !== 0 || y % 400 === 0);
  const days = [31, leap ? 29 : 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][m - 1];
  if (!day) return { from: prefix + '-01', to: prefix + '-' + days };
  if (Number(day) < 1 || Number(day) > days) refuse('invalid_date', at);
  const exact = prefix + '-' + day.padStart(2, '0');
  return { from: exact, to: exact };
}

function gregorian(value: string) {
  return value.replace(/^(?:@#DGREGORIAN@|GREGORIAN) /, '');
}

function dateSpan(at: Line, knownFrom?: string, unbounded: 'unbounded_date' | 'missing_alive_date' = 'unbounded_date'): Span {
  checkFields(at, ['TIME']);
  const value = gregorian(at.value.trim().toUpperCase().replace(/\s+/g, ' '));
  const between = /^(?:BET (.+) AND (.+)|FROM (.+) TO (.+))$/.exec(value);
  if (between) {
    const left = endpoint(gregorian(between[1] ?? between[3]), at);
    const right = endpoint(gregorian(between[2] ?? between[4]), at);
    if (left.from > right.to) refuse('invalid_date', at);
    return { from: left.from, to: right.to };
  }
  if (value.startsWith('BEF ')) {
    const { from } = endpoint(gregorian(value.slice(4)), at);
    if (!knownFrom) refuse(unbounded, at);
    const priorDay = new Date(Date.parse(from) - 86_400_000).toISOString().slice(0, 10);
    if (knownFrom > priorDay) refuse('conflicting_dates', at);
    return { from: knownFrom, to: priorDay };
  }
  if (/^(?:ABT|CAL|EST|AFT|FROM|TO)(?: |$)/.test(value)) refuse(unbounded, at);
  return endpoint(value, at);
}

function readPerson(record: Line, id: string, notes: Set<string>): Person {
  checkFields(record, ['NAME', 'SEX', 'BIRT', 'DEAT', 'FAMC', 'FAMS', 'EVEN']);
  const names = record.children.filter(({ tag }) => tag === 'NAME');
  for (const entry of names) checkFields(entry, ['TYPE', 'NPFX', 'GIVN', 'NICK', 'SPFX', 'SURN', 'NSFX']);
  if (names.length > 1) notes.add('Only the first name listed for each person was kept.');
  const nameLine = names[0];
  const name = nameLine?.value.replace(/[/]/g, ' ').trim().replace(/\s+/g, ' ');
  if (!name || name.length > familyFieldLimits.name) refuse('invalid_name', nameLine ?? record);
  const sex = single(record, 'SEX');
  if (sex) checkFields(sex, []);

  const birth = single(record, 'BIRT');
  const death = single(record, 'DEAT');
  for (const event of [birth, death]) {
    if (!event) continue;
    if (!/^(?:Y)?$/i.test(event.value.trim())) refuse('unsupported_record', event);
    checkFields(event, ['DATE', 'PLAC', 'AGE', 'ADDR', 'CAUS', 'TYPE', 'AGNC']);
  }
  const birthDate = single(birth, 'DATE');
  const born = birthDate && dateSpan(birthDate);
  // A birth is never a day known alive: a person born after a death must not read as having
  // outlived it. Only a Known alive event gives one; everyone else living is asked.
  let alive: string | undefined;
  for (const event of record.children.filter(({ tag }) => tag === 'EVEN')) {
    const type = single(event, 'TYPE');
    const kind = (type?.value ?? event.value).trim();
    if (/\b(?:will|testament)\b/i.test(event.value)) refuse('unsupported_will', event);
    if (/\b(?:will|testament)\b/i.test(kind)) refuse('unsupported_will', type ?? event);
    if (/\badopt/i.test(event.value)) refuse('unsupported_adoption', event);
    if (/\badopt/i.test(kind)) refuse('unsupported_adoption', type ?? event);
    if (/^known alive$/i.test(kind)) {
      checkFields(event, ['TYPE', 'DATE', 'PLAC']);
      const date = single(event, 'DATE');
      if (!date) refuse('missing_alive_date', event);
      if (!date.value.trim()) refuse('missing_alive_date', date);
      const span = dateSpan(date, undefined, 'missing_alive_date');
      if (span.from !== span.to) refuse('missing_alive_date', date);
      if (born && span.from < born.from) refuse('conflicting_dates', date);
      if (!alive || alive < span.from) alive = span.from;
    } else {
      refuse('unsupported_record', type ?? event);
    }
  }

  let died: Span | undefined;
  if (death) {
    const date = single(death, 'DATE');
    if (!date) refuse('missing_death_date', death);
    const lower = alive ?? born?.from;
    died = dateSpan(date, lower);
    if (lower && lower > died.to) refuse('conflicting_dates', date);
    if (lower && lower > died.from) died = { from: lower, to: died.to };
  }
  if (birth) notes.add('The family file did not keep birth dates as a separate field.');
  return { id, record, name, sex: sex?.value.trim(), born, alive, died };
}

function recordLink(at: Line, records: Map<string, Line>, tag: string) {
  const value = at.value.trim();
  const target = pointer.test(value) ? records.get(value) : undefined;
  if (!target || target.tag !== tag) refuse('missing_reference', at);
  return target;
}

function readLinks(people: Map<Line, Person>, families: Line[], records: Map<string, Line>, notes: Set<string>) {
  const forFamily = new Map<Line, Map<Person, Line>>(families.map((family) => [family, new Map()]));
  const parents = new Map<Line, Person[]>();
  const marriages: Marriage[] = [];
  const memberships = new Map<Person, Line>();

  function linkChild(child: Person, family: Line, at: Line) {
    checkFields(at, ['PEDI', 'STAT']);
    const kind = single(at, 'PEDI');
    const status = single(at, 'STAT');
    if (kind && /^adopt/i.test(kind.value.trim())) refuse('unsupported_adoption', kind);
    if (kind && !/^birth$/i.test(kind.value.trim())) refuse('unsupported_child_link', kind);
    if (status && !/^proven$/i.test(status.value.trim())) refuse('unsupported_child_link', status);
    const existing = memberships.get(child);
    if (existing && existing !== family) refuse('multiple_child_families', at);
    memberships.set(child, family);
    const links = forFamily.get(family)!;
    if (!links.has(child)) links.set(child, at);
  }

  for (const family of families) {
    checkFields(family, ['HUSB', 'WIFE', 'CHIL', 'MARR', 'NCHI']);
    const spouses = ['HUSB', 'WIFE'].flatMap((tag) => {
      const link = single(family, tag);
      if (!link) return [];
      checkFields(link, []);
      return [people.get(recordLink(link, records, 'INDI'))!];
    });
    const [left, right] = spouses;
    if (left && left === right) refuse('invalid_relationship', single(family, 'WIFE') ?? family);
    parents.set(family, spouses);
    const event = single(family, 'MARR');
    if (event || right) {
      if (!event || !left || !right || !/^(?:Y)?$/i.test(event.value.trim())) {
        refuse('unsupported_marriage', event ?? single(family, 'WIFE') ?? family);
      }
      checkFields(event, ['DATE', 'PLAC', 'AGE', 'ADDR', 'AGNC', 'HUSB', 'WIFE']);
      for (const tag of ['HUSB', 'WIFE']) {
        const detail = single(event, tag);
        if (!detail) continue;
        if (detail.value.trim()) refuse('invalid_gedcom', detail);
        checkFields(detail, ['AGE']);
      }
      const date = single(event, 'DATE');
      const start = date && dateSpan(date);
      if (date && start && [left, right].some(({ died }) => died && start.to > died.from)) {
        refuse('unsupported_marriage', date);
      }
      if (date) notes.add('Marriage dates were checked. The family file does not keep them.');
      marriages.push({ left, right, event, start });
    }
    for (const at of family.children.filter(({ tag }) => tag === 'CHIL')) {
      linkChild(people.get(recordLink(at, records, 'INDI'))!, family, at);
    }
  }

  for (const person of people.values()) {
    for (const line of person.record.children) {
      if (line.tag !== 'FAMC' && line.tag !== 'FAMS') continue;
      const family = recordLink(line, records, 'FAM');
      if (line.tag === 'FAMC') {
        linkChild(person, family, line);
      } else {
        checkFields(line, []);
        if (!parents.get(family)?.includes(person)) refuse('invalid_relationship', line);
      }
    }
  }

  const children: ChildLink[] = [];
  for (const [family, links] of forFamily) {
    const familyParents = parents.get(family)!;
    const count = single(family, 'NCHI');
    if (count && (!/^\d+$/.test(count.value.trim()) || Number(count.value) !== links.size)) {
      refuse('invalid_relationship', count);
    }
    for (const [child, at] of links) {
      if (!familyParents.length || familyParents.includes(child)) refuse('invalid_relationship', at);
      for (const parent of familyParents) children.push({ child, parent, at });
    }
  }
  return { marriages, children };
}

function checkParentLinks(children: ChildLink[]) {
  const linksToChildren = new Map<Person, ChildLink[]>();
  const parentCount = new Map<Person, number>();
  for (const link of children) {
    const links = linksToChildren.get(link.parent) ?? [];
    links.push(link);
    linksToChildren.set(link.parent, links);
    parentCount.set(link.child, (parentCount.get(link.child) ?? 0) + 1);
  }

  const queue = [...linksToChildren.keys()].filter((person) => !parentCount.has(person));
  for (const parent of queue) {
    for (const { child } of linksToChildren.get(parent) ?? []) {
      const remaining = parentCount.get(child)! - 1;
      parentCount.set(child, remaining);
      if (!remaining) queue.push(child);
    }
  }
  const cycle = children.find(({ parent, child }) => parentCount.get(parent) && parentCount.get(child));
  if (cycle) refuse('invalid_relationship', cycle.at);
}

function checkMarriages(marriages: Marriage[]) {
  const byPartner = new Map<Person, { spouse: Person; start?: Span }[]>();
  for (const { left, right, start, event } of marriages) {
    for (const [partner, spouse] of [[left, right], [right, left]]) {
      const priorRows = byPartner.get(partner) ?? [];
      for (const prior of priorRows) {
        if (prior.spouse === spouse) refuse('invalid_relationship', event);
        const priorEndsFirst = prior.spouse.died && start && prior.spouse.died.to < start.from;
        const currentEndsFirst = spouse.died && prior.start && spouse.died.to < prior.start.from;
        if (!priorEndsFirst && !currentEndsFirst) refuse('overlapping_marriages', event);
      }
      priorRows.push({ spouse, start });
      byPartner.set(partner, priorRows);
    }
  }
}

function marriageRows(marriages: Marriage[], holder: Person, row: (person: Person) => number) {
  return marriages.map(({ left, right, event }): FamilyFileValues['marriages'][number] => {
    // The form stores only the spouse's sex. Use the person who can inherit from the other.
    let spouse = right;
    if (right.id === holder.id) spouse = left;
    else if (left.id !== holder.id) {
      if (left.died && right.died && left.died.from <= right.died.to && right.died.from <= left.died.to) {
        refuse('unsupported_marriage', event);
      }
      if (right.died && (!left.died || right.died.to < left.died.from)) spouse = left;
    }
    if (spouse.sex !== 'F' && spouse.sex !== 'M') {
      refuse('unknown_spouse_sex', single(spouse.record, 'SEX') ?? spouse.record);
    }
    const partner = spouse === right ? left : right;
    return { spouse: row(spouse), sex: spouse.sex, ...(partner.id === holder.id ? {} : { partner: row(partner) }) };
  });
}

function deathText({ from, to }: Span) {
  return from === to ? from : from + ' to ' + to;
}

export function parseGedcom(text: string): GedcomResult {
  try {
    const { roots, head, lines, records } = readLines(text);
    const notes = new Set<string>();
    const people = new Map<Line, Person>();
    const families: Line[] = [];

    checkFields(head, ['DEST', 'DATE', 'FILE', 'GEDC', 'CHAR', 'COPR', 'SUBM', 'SUBN', 'SCHMA', 'PLAC']);
    for (const line of lines) {
      const metadata = sourceTags.has(line.tag) || noteTags.has(line.tag);
      if (metadata && !line.id && pointer.test(line.value.trim())) {
        const sharedNote = line.tag === 'NOTE' && records.get(line.value.trim())?.tag === 'SNOTE';
        recordLink(line, records, sharedNote ? 'SNOTE' : line.tag);
      }
      if (metadata || line.tag === 'PLAC') {
        notes.add('Sources, notes and places were left out of the family file.');
      }
    }
    for (const record of roots) {
      if (record.tag === 'INDI' || record.tag === 'FAM') {
        if (!record.id || record.value.trim()) refuse('invalid_gedcom', record);
        if (record.tag === 'INDI') people.set(record, readPerson(record, record.id, notes));
        else families.push(record);
      } else if (!sourceTags.has(record.tag) && !noteTags.has(record.tag)) {
        refuse('unsupported_record', record);
      }
    }
    const { marriages, children } = readLinks(people, families, records, notes);
    checkParentLinks(children);
    const members = [...people.values()];
    const deceased = members.filter((person): person is Person & { died: Span } => person.died !== undefined);
    if (!deceased.length) refuse('missing_holder', members[0]?.record ?? head);
    checkMarriages(marriages);

    const withParents = new Set(children.map(({ child }) => child.id));
    const candidates = deceased.filter(({ id }) => !withParents.has(id))
      .sort((left, right) => left.died.from.localeCompare(right.died.from));
    const needAlive = members.filter(({ died, alive }) => !died && !alive);
    const questions: GedcomQuestion[] = [
      {
        kind: 'first_holder', prompt: 'Who first held the land?',
        candidates: candidates.map(({ name, died }) => ({ name, died: deathText(died) })),
      },
      { kind: 'land_name', prompt: 'What is the name of the land?' },
      { kind: 'starting_share', prompt: 'What share did the first holder own? Enter a fraction such as 1/1.' },
      ...needAlive.map(({ name }): GedcomQuestion => ({
        kind: 'known_alive', person: name,
        prompt: `When did you last know ${name} was alive? Today's date is fine if they are alive today.`,
      })),
    ];
    const draft: GedcomDraft = {
      people: members, marriages, children,
      holderCandidateIds: candidates.map(({ id }) => id), knownAlivePersonIds: needAlive.map(({ id }) => id),
    };
    if (children.length) notes.add('Confirm whether each child can inherit.');
    if (marriages.length) notes.add('Enter any recorded choice a widow made about her share.');
    return { draft, questions, notes: [...notes] };
  } catch (error) {
    if (error instanceof GedcomRefusal) return { refused: [error.refusal] };
    throw error;
  }
}

// The family form keeps no birth dates, and every living person in it reads as alive on the day
// entered, so a recorded birth that could fall on or after a death would let that person inherit
// from it (given the birth, the engine refuses: posthumous_child, birth_unclear, spouse_born_after,
// child_born_before_parent). The import stops on such a birth, naming both people. A child, spouse
// or parent is checked against the death they would inherit from. A relative further out takes
// only when no closer relative does: a closer one who survived takes first, and one who died first
// gives that closer link an earlier death, which its own check compares. Only people linked to the
// chosen holder count: another family in the same file can't receive this land.
// Known over-refusal: a grandchild born after their own parent died stops the import even when that
// parent died before the holder and the grandchild was born before the holder died.
function checkBirths(holder: Person, holderDied: Span, marriages: Marriage[], children: ChildLink[]) {
  const next = new Map<string, Person[]>();
  const join = (one: Person, other: Person) => next.set(one.id, [...next.get(one.id) ?? [], other]);
  for (const { left, right } of marriages) { join(left, right); join(right, left); }
  for (const { child, parent } of children) { join(child, parent); join(parent, child); }
  const linked = new Set([holder.id]);
  const queue = [holder.id];
  for (let id = queue.shift(); id !== undefined; id = queue.shift()) {
    for (const { id: other } of next.get(id) ?? []) {
      if (!linked.has(other)) { linked.add(other); queue.push(other); }
    }
  }
  // Could the heir have been born on or after the decedent died? Not when the heir's own death
  // shows they died first, which the engine reads before any birth, nor when the heir is known to
  // be born by an earlier day (a marriage date).
  const check = (heir: Person, decedent: Person, bornBy?: string) => {
    if (!heir.born || !decedent.died || heir.born.to < decedent.died.from) return;
    if (heir.died && heir.died.to < decedent.died.from) return;
    if (bornBy && bornBy < decedent.died.from) return;
    refuse('born_after_death', heir.record, `${heir.name} may have been born after ${decedent.name} died. `
      + 'The family form cannot keep birth dates, so it cannot work out that share.');
  };
  for (const { child, parent } of children) {
    if (!linked.has(child.id)) continue;
    if (child.born && parent.born && child.born.to < parent.born.from) {
      refuse('born_before_parent', child.record, `${child.name} is recorded as born before ${parent.name}, their parent.`);
    }
    check(child, parent);
    // A child who died before the holder never held this land, so a parent can't inherit it from them.
    if (child.died && child.died.to >= holderDied.from) check(parent, child);
  }
  for (const { left, right, start } of marriages) {
    if (!linked.has(left.id)) continue;
    // Each spouse was born by the last possible day of a dated marriage.
    check(left, right, start?.to);
    check(right, left, start?.to);
  }
}

export function completeGedcomFamily(draft: GedcomDraft, answers: GedcomAnswers): CompletedGedcom {
  try {
    const { people, marriages, children } = draft;
    const holder = people.find(({ id }) => id === answers.first_holder);
    if (!holder) refuse('invalid_holder');
    const holderLink = children.find(({ child }) => child.id === holder.id);
    if (holderLink) refuse('holder_is_child', holderLink.at);
    if (!holder.died) refuse('invalid_holder');
    checkBirths(holder, holder.died, marriages, children);

    const tract = answers.land_name?.trim();
    if (!tract || tract.length > familyFieldLimits.name || /[\r\n]/.test(tract)) refuse('invalid_land_name');
    const share = answers.starting_share?.trim();
    if (!share || share.length > familyFieldLimits.share || /[\r\n]/.test(share)) refuse('invalid_share');
    const parts = shareParts(share);
    if (!parts || BigInt(parts[1]) <= 0n || BigInt(parts[1]) > BigInt(parts[2])) refuse('invalid_share');

    const heirs: FamilyFileValues['heirs'] = [];
    const numbers = new Map<string, number>();
    for (const person of people) {
      if (person === holder) continue;
      const { id, name, born, alive, died, record } = person;
      numbers.set(id, heirs.length + 1);
      if (died) {
        heirs.push({ name, evidence: 'died', day: died.from, ...(died.to !== died.from ? { died_to: died.to } : {}) });
      } else {
        const day = alive ?? answers.known_alive?.[id]?.trim();
        if (!isDate(day)) refuse('invalid_date', record);
        if (born && day < born.from) refuse('alive_before_birth', record);
        heirs.push({ name, evidence: 'alive', day });
      }
    }
    const row = (person: Person) => numbers.get(person.id)!;
    const family: FamilyFileValues = {
      holder: holder.name,
      tract,
      share,
      death: deathText(holder.died),
      heirs,
      marriages: marriageRows(marriages, holder, row),
      children: children.map(({ child, parent }) => ({
        child: row(child), parent: parent.id === holder.id ? firstHolder : row(parent), eligible: '',
      })),
      electionAnswer: '',
    };
    try {
      serializeFamilyFile(family);
    } catch {
      refuse('invalid_family_file');
    }
    return { family };
  } catch (error) {
    if (error instanceof GedcomRefusal) return { refused: [error.refusal] };
    throw error;
  }
}

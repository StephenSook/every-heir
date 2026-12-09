import type { RelateDb } from '@relate/relate-wasm';
import type { FamilyExport, Person } from './export-types';
import { eligibilityRefusal } from './child-eligibility';
import { query, ReplayRefusal } from './graph';
import { childMarriedLoop, cycleLoop, marriageLoop, type Loop } from './loop';

type Span = [string, string] | null;
type Dates = { born?: Span; died?: Span; alive_on?: string | null };
export type EditChange =
  | ({ kind: 'add_person'; id: string; name: string; sex?: Person['sex']; spouse_election?: string | null } & Dates)
  // eligible is the answer to the child-eligibility question: only 'yes' adds a line that can inherit.
  | { kind: 'add_child'; child: string; parent: string; eligible?: '' | 'yes' | 'no' }
  | { kind: 'add_marriage'; a: string; b: string }
  | ({ kind: 'move_dates'; id: string } & Dates)
  // The election recorded at that person's death, once the record states it (engine.py
  // _record_election). One already recorded is refused: forget it first.
  | { kind: 'record_election'; id: string; election: 'child_part' | 'dower' }
  | { kind: 'forget_election'; id: string };

// engine.py RECORDABLE_ELECTIONS: the two elections a widow can make. 'none' is a fact the form
// can enter with a person, not an election an edit records.
const RECORDABLE_ELECTIONS: ReadonlySet<unknown> = new Set(['child_part', 'dower']);

type Facts = FamilyExport['facts'];
type Dated = Pick<Person, 'died_from' | 'died_to' | 'alive_on'>;

function refuse(code: string, loop?: Loop): never {
  throw new ReplayRefusal(null, [code], [], loop);
}

export function date(value: string | null) {
  if (value === null) return null;
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value) || value.startsWith('0000-')) refuse('bad_value');
  const parsed = new Date(value);
  if (!Number.isFinite(parsed.valueOf()) || parsed.toISOString().slice(0, 10) !== value) refuse('bad_value');
  return value;
}

function span(value: Span): [string | null, string | null] {
  if (value === null) return [null, null];
  if (!Array.isArray(value) || value.length !== 2 || !value[0] || !value[1]) refuse('bad_value');
  const [from, to] = value.map(date);
  if (from! > to!) refuse('bad_date_range');
  return [from, to];
}

function withDates(person: Person, changes: Dates): Person {
  const [born_from, born_to] = changes.born === undefined ? [person.born_from, person.born_to] : span(changes.born);
  const [died_from, died_to] = changes.died === undefined ? [person.died_from, person.died_to] : span(changes.died);
  const alive_on = changes.alive_on === undefined ? person.alive_on : date(changes.alive_on);
  if (died_to && ((born_from && born_from > died_to) || (alive_on && alive_on > died_to))) refuse('bad_date_range');
  return { ...person, born_from, born_to, died_from, died_to, alive_on };
}

function outlived(person: Dated, other: Dated): boolean {
  return !!other.died_to && [person.died_from, person.alive_on].some((day) => !!day && day > other.died_to!);
}

// engine.py deaths_ordered: the dates show which of two people died first.
export function deathsOrdered(a: Dated, b: Dated): boolean {
  return outlived(a, b) || outlived(b, a);
}

export function applyChange(db: RelateDb, facts: Facts, change: EditChange) {
  switch (change.kind) {
    case 'add_person': {
      const { id, name, sex = null, spouse_election = null } = change;
      const person = withDates({ id, name, sex, spouse_election,
        born_from: null, born_to: null, died_from: null, died_to: null, alive_on: null }, change);
      if (sex !== null && sex !== 'F' && sex !== 'M') refuse('bad_value');
      if (spouse_election !== null && !['child_part', 'dower', 'none'].includes(spouse_election)) refuse('bad_value');
      if (facts.people.some((entry) => entry.id === id)) refuse('duplicate_person');
      query(db, 'add_person', person);
      facts.people.push(person);
      return;
    }
    case 'add_child': {
      const { child, parent } = change;
      const [guard] = query<{
        cycle: boolean; born_before_parent: boolean; already_linked: boolean; married_in_line: boolean;
      }>(
        db, 'guard_add_child', { child, parent });
      if (!guard) refuse('unknown_person');
      if (guard.cycle) refuse('cycle', cycleLoop(db, child, parent));
      if (guard.born_before_parent) refuse('child_born_before_parent');
      if (guard.already_linked) refuse('already_linked');
      if (guard.married_in_line) refuse('married_in_line', childMarriedLoop(db, child, parent));
      // As in the new-family form and the phones: without a yes to the eligibility question the
      // link would carry a share nobody confirmed, so the change is refused.
      const unconfirmed = eligibilityRefusal(change.eligible);
      if (unconfirmed) refuse(unconfirmed);
      query(db, 'add_child', { child, parent });
      facts.child_of.push({ child, parent });
      return;
    }
    case 'add_marriage': {
      const { a, b } = change;
      if (a === b) refuse('bad_value');
      const [{ n }] = query<{ n: bigint }>(db, 'count_people', { ids: [a, b] });
      if (n !== 2n) refuse('unknown_person');
      const [guard] = query<{ married_in_line: boolean }>(db, 'guard_add_marriage', { a, b });
      if (guard.married_in_line) refuse('married_in_line', marriageLoop(db, a, b));
      query(db, 'add_marriage', { a, b });
      facts.married.push({ a, b });
      return;
    }
    case 'record_election': {
      const { id, election } = change;
      // The value is checked before the person, as the engine checks it: a list or an object from a
      // caller is never a valid election, whoever it names.
      if (typeof election !== 'string' || !RECORDABLE_ELECTIONS.has(election)) refuse('bad_value');
      const [row] = query<{ name: string; before: string | null }>(db, 'set_spouse_election', { id, election });
      if (!row) refuse('unknown_person');
      // The statement keeps an election already there, so an edit never replaces a recorded fact
      // without the user forgetting it first. The candidate graph is thrown away on this refusal.
      if (row.before != null) refuse('bad_value');
      const index = facts.people.findIndex((person) => person.id === id);
      if (index >= 0) facts.people[index] = { ...facts.people[index], spouse_election: election };
      return;
    }
    case 'move_dates':
    case 'forget_election': {
      const { id } = change;
      const index = facts.people.findIndex((person) => person.id === id);
      if (index < 0) refuse('unknown_person');
      const old = facts.people[index];
      if (change.kind === 'forget_election') {
        query(db, 'clear_spouse_election', { id });
        facts.people[index] = { ...old, spouse_election: null };
        return;
      }
      const person = withDates(old, change);
      const { born_from, born_to, died_from, died_to, alive_on } = person;
      const [guard] = query<{ born_before_parent: boolean; together: Dated[] }>(
        db, 'guard_dates', { id, born_from, born_to });
      if (guard.born_before_parent) refuse('child_born_before_parent');
      for (const other of guard.together) {
        if (!died_from || !died_to) refuse('bad_value');
        if (outlived(person, other) || outlived(other, person)) refuse('deaths_ordered');
      }
      query(db, 'set_dates', { id, born_from, born_to, died_from, died_to, alive_on });
      facts.people[index] = person;
      return;
    }
    default:
      refuse('bad_value');
  }
}

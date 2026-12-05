import type { EditChange } from './edit-facts';
import type { FamilyExport } from './export-types';

// A late heir is an example child the record does not name, added under one dead person. The
// child is born a year before that person's death, so it is born in time to inherit, and is known
// alive on the latest date anywhere in the record, so it outlives every death in it.
export const lateHeirName = 'Late heir (example)';
// The one-press Reed example in the top bar, a child of Rachel Norman Reed.
export const reedLateHeirId = 'reed-late-heir';

export function lateHeirId(parent: string) {
  return `late-heir-${parent}`;
}

function yearBefore(date: string) {
  const year = String(Number(date.slice(0, 4)) - 1).padStart(4, '0');
  const rest = date.slice(4) === '-02-29' ? '-02-28' : date.slice(4);
  return `${year}${rest}`;
}

function latestDate(facts: FamilyExport['facts']) {
  const dates = facts.people.flatMap(({ born_to, died_to, alive_on }) => [born_to, died_to, alive_on])
    .filter((date): date is string => !!date);
  return dates.reduce((latest, date) => date > latest ? date : latest);
}

// One late heir at a time: a card's, or the Reed example the top bar adds.
export function hasLateHeir(facts: FamilyExport['facts']) {
  return facts.people.some(({ id }) => id === reedLateHeirId || id.startsWith('late-heir-'));
}

// The people whose card offers a late heir on `asof`: dead by then, and either their death was
// settled, or the record gives it no outcome and they have children, so a share can pass through
// them by representation. A death the record refuses stays refused when the family is edited,
// so a late heir there would change nothing.
export function lateHeirParents(facts: FamilyExport['facts'],
  deaths: readonly { person: string; settled: boolean; codes: readonly string[] }[], asof: string) {
  const parents = new Set<string>();
  if (hasLateHeir(facts)) return parents;
  const outcome = new Map(deaths.map((death) => [death.person, death]));
  const parentsOfChildren = new Set(facts.child_of.map(({ parent }) => parent));
  for (const person of facts.people) {
    if (!person.died_to || person.died_to > asof) continue;
    const death = outcome.get(person.id);
    const open = death ? death.settled : parentsOfChildren.has(person.id);
    const leftOut = death && !death.settled && death.codes.length === 0 && parentsOfChildren.has(person.id);
    if ((open || leftOut) && lateHeirChanges(facts, person.id, 'yes')) parents.add(person.id);
  }
  return parents;
}

// The add_person and add_child changes for a late heir under `parent`, or undefined when there is
// none to add: the parent is not a dead person in the record, or was born less than a year before
// dying, or the child is already there.
export function lateHeirChanges(facts: FamilyExport['facts'], parent: string,
  eligible: '' | 'yes' | 'no'): EditChange[] | undefined {
  const person = facts.people.find(({ id }) => id === parent);
  const id = lateHeirId(parent);
  if (!person?.died_from || facts.people.some((each) => each.id === id)) return undefined;
  const born = yearBefore(person.died_from);
  if (person.born_to && born < person.born_to) return undefined;
  return [
    { kind: 'add_person', id, name: lateHeirName, born: [born, born], alive_on: latestDate(facts) },
    { kind: 'add_child', child: id, parent, eligible },
  ];
}

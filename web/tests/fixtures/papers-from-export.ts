import type { FamilyExport } from '../../src/engine/export-types';

// The papers a date's owner paths call for, worked out from a family export alone: walk every
// settled share from each first holder, through each death the date counts, to that date's owners.
// Each decedent on a walk needs a death record and each share to a spouse a marriage record, each
// holding up the owners its walks reach. Marriage keys are the two ids, sorted, joined by '+'.
export function papersFromExport(family: Pick<FamilyExport, 'facts' | 'deaths' | 'expected'>, asof: string) {
  const people = new Map(family.facts.people.map((person) => [person.id, person]));
  const owners = new Set(family.expected[asof].map(({ owner }) => owner));
  const counted = new Set(family.deaths.filter(({ person, settled }) =>
    settled && (people.get(person)?.died_to ?? '9999') <= asof).map(({ person }) => person));
  const heirs = new Map(family.deaths.map(({ person, shares }) => [person, shares.map(({ heir }) => heir)]));
  const spouses = new Set(family.facts.married.flatMap(({ a, b }) => [`${a}>${b}`, `${b}>${a}`]));
  const deaths = new Map<string, Set<string>>();
  const marriages = new Map<string, Set<string>>();
  function walk(person: string, trail: [string, string][]) {
    if (!counted.has(person)) {
      if (!owners.has(person)) throw new Error(`${person} holds a share on ${asof} but is not an owner.`);
      for (const [from, to] of trail) {
        deaths.set(from, (deaths.get(from) ?? new Set()).add(person));
        if (spouses.has(`${from}>${to}`)) {
          const key = [from, to].sort().join('+');
          marriages.set(key, (marriages.get(key) ?? new Set()).add(person));
        }
      }
      return;
    }
    for (const heir of heirs.get(person) ?? []) walk(heir, [...trail, [person, heir]]);
  }
  for (const { person } of family.facts.held) walk(person, []);
  return { deaths, marriages, people };
}

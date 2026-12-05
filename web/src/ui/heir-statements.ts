import type { FamilyExport } from '../engine/export-types';
import type { PathStep } from '../engine/paths';

// Georgia's petition for letters of administration (standard form GPCSF 3) asks for facts that rule
// out other heirs, and its instructions give sample statements. The worksheet turns the two that fit
// an owner path into lines: one on each decedent's children, and one on their siblings when a share
// passed to a sibling. The record only holds the people entered for inheritance, so each line shows
// who is on record and leaves the form's statement unchecked, for the family to confirm. Quoted from
// the form (read 2026-12-05).
export const heirStatementSource = {
  publisher: 'Georgia probate court standard form GPCSF 3, Petition for Letters of Administration',
  quotes: [
    'Decedent was or was not married at the time of his death and had no children born, adopted, living, or deceased, other than listed herein',
    'Decedent had no other siblings half or whole other than those listed herein',
  ],
  url: 'https://gaprobate.gov/wp-content/uploads/2024/04/GPCSF-3-Petition-for-Letters-of-Administration.pdf',
} as const;

// record: who the record holds. confirm: the form's statement, which the record cannot make.
export type HeirStatement = { person: string; kind: 'children' | 'siblings'; record: string; confirm: string };

function listNames(names: readonly string[]): string {
  return names.length < 2 ? names.join('') : `${names.slice(0, -1).join(', ')} and ${names.at(-1)}`;
}

/**
 * The "no other heirs" lines for the given decedents, in the order given: each one's recorded
 * children, and their recorded siblings when one of the steps passes a share from them to a sibling.
 */
export function heirStatements(decedents: readonly string[], steps: readonly Pick<PathStep, 'from' | 'to'>[],
  childOf: FamilyExport['facts']['child_of'], people: readonly { id: string; name: string }[]): HeirStatement[] {
  const order = new Map(people.map(({ id }, index) => [id, index]));
  const name = (id: string) => people.find((person) => person.id === id)?.name ?? id;
  const byOrder = (ids: Iterable<string>) => [...new Set(ids)].sort((a, b) => (order.get(a) ?? 0) - (order.get(b) ?? 0));
  const parentsOf = (id: string) => childOf.filter(({ child }) => child === id).map(({ parent }) => parent);
  const siblingsOf = (id: string) => byOrder(childOf
    .filter(({ parent, child }) => child !== id && parentsOf(id).includes(parent)).map(({ child }) => child));
  return decedents.flatMap((person) => {
    const children = byOrder(childOf.filter(({ parent }) => parent === person).map(({ child }) => child)).map(name);
    const lines: HeirStatement[] = [{ person, kind: 'children',
      record: `Children of ${name(person)} on record: ${children.length ? listNames(children) : 'none'}.`,
      confirm: children.length ? 'No other children, born, adopted, living, or deceased.'
        : 'No children, born, adopted, living, or deceased.' }];
    const siblings = siblingsOf(person);
    if (steps.some(({ from, to }) => from === person && siblings.includes(to))) {
      lines.push({ person, kind: 'siblings', record: `Siblings of ${name(person)} on record: ${listNames(siblings.map(name))}.`,
        confirm: 'No other siblings, half or whole.' });
    }
    return lines;
  });
}

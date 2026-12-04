import type { Heir } from './court-example';

type HeirEvidence = Pick<Heir, 'id' | 'evidence' | 'day' | 'dayTo'>;
type Status = 'predeceased' | 'survives' | 'unclear';
type Descendant = { id: string; parent: string; depth: number; status: Status };
const maxDescentDepth = 30;

export function ownFamilyStatus({ decedent, death: [diedFrom, diedTo], eraNeedsElection, heirs, marriages, children }: {
  decedent: string;
  death: readonly [string, string];
  eraNeedsElection: boolean;
  heirs: readonly HeirEvidence[];
  marriages: readonly { spouse: string; sex: '' | 'F' | 'M' }[];
  children: readonly { child: string; parent: string }[];
}) {
  function classify({ evidence, day, dayTo }: HeirEvidence): Status {
    // The Cypher queries also handle birth dates and simultaneous deaths. The form has neither.
    // A single death date supplies both ends of the heir's death range. A range from the record
    // counts as predeceased only when its last day comes before the death begins, as the phones do.
    const diedFirst = evidence === 'died' && day;
    const diedLast = evidence === 'died' && (dayTo ?? day);
    const aliveOn = evidence === 'alive' && day;
    if (diedLast && diedLast < diedFrom) return 'predeceased';
    if (diedFirst && diedFirst > diedTo) return 'survives';
    if (aliveOn && aliveOn > diedTo) return 'survives';
    return 'unclear';
  }

  const statuses = new Map(heirs.map((heir) => [heir.id, classify(heir)]));
  const spouses = marriages.flatMap(({ spouse: id, sex }) => {
    const status = statuses.get(id);
    return status ? [{ id, sex, status }] : [];
  });
  const childrenByParent = new Map<string, string[]>();
  for (const { child, parent } of children) {
    const siblings = childrenByParent.get(parent) ?? [];
    siblings.push(child);
    childrenByParent.set(parent, siblings);
  }

  const descendants: Descendant[] = [];
  const path = new Set([decedent]);
  function visit(parent: string, depth: number) {
    for (const id of childrenByParent.get(parent) ?? []) {
      const status = statuses.get(id);
      if (!status || path.has(id)) continue;
      descendants.push({ id, parent, depth, status });
      if (depth < maxDescentDepth && status === 'predeceased') {
        path.add(id);
        visit(id, depth + 1);
        path.delete(id);
      }
    }
  }
  visit(decedent, 1);

  // The engine checks the depth of every child line before it looks at survival.
  function exceedsDescentBound(parent: string, depth: number): boolean {
    if (depth > maxDescentDepth) return true;
    for (const id of childrenByParent.get(parent) ?? []) {
      if (path.has(id)) continue;
      path.add(id);
      const over = exceedsDescentBound(id, depth + 1);
      path.delete(id);
      if (over) return true;
    }
    return false;
  }

  const survivors = spouses.filter(({ status }) => status === 'survives');
  const unclear = [...spouses, ...descendants].some(({ status }) => status === 'unclear');
  const multipleDescentLines = new Set(descendants.map(({ id }) => id)).size < descendants.length;
  // Every surviving descendant reached through predeceased people makes its line live.
  const liveLine = descendants.some(({ status }) => status === 'survives');
  const electionNeeded = eraNeedsElection && survivors.length === 1 && survivors[0].sex === 'F'
    && !unclear && !multipleDescentLines && liveLine && !exceedsDescentBound(decedent, 0);
  return { spouses, descendants, electionNeeded };
}

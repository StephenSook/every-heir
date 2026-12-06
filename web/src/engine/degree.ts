import { reducedShare, type Share } from './rational';

export const NEAREST_DEGREE = 'nearest-degree';
export const PARENTS = 'parents-second-degree';
export const HALF_BLOOD = 'half-blood';
const SIBLINGS = 'siblings-third-degree';
const NIECES_AND_NEPHEWS = 'nieces-and-nephews';
const GRANDPARENTS = 'grandparents-fourth-degree';
const UNCLES_AND_AUNTS = 'uncles-and-aunts-fifth-degree';
const FIRST_COUSINS = 'first-cousins';
const REMOTE_DEGREES = 'remote-degrees';
const BLOCKING = new Set(['unclear', 'birth_unclear', 'born_after']);

export type KinRow = {
  id: string;
  name: string;
  status: string;
  up_path: string[];
  down_path: string[];
  birth_unrecorded: boolean;
};

// A refusal reason: its code, the person it is about where one is, and the engine's own sentence.
export type Named = { code: string; about: string | null; message: string };
type Kin = Pick<KinRow, 'id' | 'status'>;
type PlannedShare = { heir: string; share: Share; quote_id: string };
type HalfBlood = [head: string, other: string];
type DegreePlan = {
  shares: PlannedShare[];
  paths: Map<string, KinRow>;
  halfBlood: Map<string, HalfBlood>;
};
type DegreeOutcome = DegreePlan | Named[];

// Compare strings in the code point order used by Python sorted().
export function compareCodePoints(left: string, right: string): number {
  let index = 0;
  while (index < left.length && index < right.length) {
    const a = left.codePointAt(index)!;
    const b = right.codePointAt(index)!;
    if (a !== b) return a - b;
    index += a > 0xffff ? 2 : 1;
  }
  return left.length - right.length;
}

// Port of live_lines.
export function liveLines<T extends Kin>(parent: string, children: Map<string, T[]>): T[] {
  return (children.get(parent) ?? []).filter(({ id, status }) =>
    status === 'survives' || (status === 'predeceased' && liveLines(id, children).length > 0));
}

function arraysEqual<T>(left: readonly T[], right: readonly T[], equal: (a: T, b: T) => boolean): boolean {
  return left.length === right.length && left.every((value, index) => equal(value, right[index]));
}

function mapsEqual<T>(left: Map<string, T>, right: Map<string, T>, equal: (a: T, b: T) => boolean): boolean {
  return left.size === right.size && [...left].every(([key, value]) => {
    const other = right.get(key);
    return other !== undefined && equal(value, other);
  });
}

function sameStrings(left: readonly string[], right: readonly string[]): boolean {
  return arraysEqual(left, right, (a, b) => a === b);
}

// DegreePlan and KinRow use Python dataclass equality, including each path's status.
export function sameDegreeOutcome(left: DegreeOutcome, right: DegreeOutcome): boolean {
  if (Array.isArray(left) || Array.isArray(right)) {
    return Array.isArray(left) && Array.isArray(right)
      && arraysEqual(left, right, (a, b) => a.code === b.code && a.about === b.about && a.message === b.message);
  }
  return arraysEqual(left.shares, right.shares, (a, b) =>
    a.heir === b.heir && a.quote_id === b.quote_id && a.share.num === b.share.num && a.share.den === b.share.den)
    && mapsEqual(left.paths, right.paths, (a, b) =>
      a.id === b.id && a.name === b.name && a.status === b.status && a.birth_unrecorded === b.birth_unrecorded
      && sameStrings(a.up_path, b.up_path) && sameStrings(a.down_path, b.down_path))
    && mapsEqual(left.halfBlood, right.halfBlood, sameStrings);
}

// Port of _unclear: the message for a relative the record does not show outlived the decedent.
export function unclearMessage(who: string, decedent: string): string {
  return `the record does not show whether ${who} outlived ${decedent}: no date places them alive,`
    + ` or dead, on a day after ${decedent}'s last possible death day`;
}

// Port of _blocked. who is the decedent's name.
function blocked(ids: string[], status: Map<string, string>, names: Map<string, string>, who: string): Named[] {
  return ids.flatMap((id) => {
    const state = status.get(id)!;
    const name = names.get(id)!;
    if (state === 'unclear') return [{ code: 'survivorship_unclear', about: name, message: unclearMessage(name, who) }];
    if (state === 'birth_unclear') {
      return [{ code: state, about: name, message: `${name}'s birth date range overlaps ${who}'s death` }];
    }
    if (state === 'born_after') return [{ code: state, about: name, message: `${name} was born after ${who} died` }];
    return [];
  });
}

// Port of plan_by_degree. Keep the order of classes, refusals and paths. who is the decedent's
// name, which the refusal messages use.
export function planByDegree(decedent: string, who: string, rows: KinRow[]): DegreeOutcome {
  const names = new Map(rows.map(({ id, name }) => [id, name]));
  const status = new Map(rows.map(({ id, status }) => [id, status]));
  const first = new Map<string, KinRow>();
  for (const row of rows) {
    if (!first.has(row.id)) first.set(row.id, row);
  }

  const rise = (row: KinRow) => row.up_path.length - 1;
  const fall = (row: KinRow) => row.down_path.length - 1;
  const distance = (row: KinRow) => rise(row) + fall(row);
  const at = (up: number, down: number) =>
    [...new Set(rows.filter((row) => rise(row) === up && fall(row) === down).map(({ id }) => id))].sort(compareCodePoints);
  const equal = (ids: string[], quote_id: string): PlannedShare[] =>
    ids.map((heir) => ({ heir, share: reducedShare(1n, BigInt(ids.length)), quote_id }));
  const allPredeceased = (ids: string[]) => ids.every((id) => status.get(id) === 'predeceased');

  const parents = at(1, 0);
  const grandparents = at(2, 0);
  const parentsOf = new Map(parents.map((parent) => [parent, new Set(
    rows.filter((row) => rise(row) === 2 && fall(row) === 1 && row.id === parent)
      .map(({ down_path }) => down_path[0]),
  )]));

  function counted(heir: string): KinRow {
    return rows.find(({ id, down_path }) => id === heir && allPredeceased(down_path.slice(1, -1))) ?? first.get(heir)!;
  }

  function done(shares: PlannedShare[], halfBlood = new Map<string, HalfBlood>()): DegreePlan {
    return { shares, paths: new Map(shares.map(({ heir }) => [heir, counted(heir)])), halfBlood };
  }

  const blockedParents = blocked(parents, status, names, who);
  if (blockedParents.length) return blockedParents;
  const aliveParents = parents.filter((id) => status.get(id) === 'survives');
  if (aliveParents.length) return done(equal(aliveParents, PARENTS));

  // Build the lines below dead heads. Stop at deepest when the class has a limit.
  function tree(up: number, heads: string[], deepest?: number) {
    const children = new Map<string, Kin[]>([['', heads.map((id) => ({ id, status: status.get(id)! }))]]);
    const below = new Map<string, Set<string>>();
    for (const row of rows) {
      const { id, down_path } = row;
      if (rise(row) === up && fall(row) >= 2 && heads.includes(down_path[1])
          && (deepest === undefined || fall(row) <= deepest) && allPredeceased(down_path.slice(1, -1))) {
        const seen = below.get(id) ?? new Set<string>();
        seen.add(down_path[down_path.length - 2]);
        below.set(id, seen);
      }
    }
    for (const [kin, seen] of below) {
      if (heads.includes(kin)) seen.add('');
    }

    function reachable(kin: string): boolean {
      if (status.get(kin) !== 'predeceased') return true;
      if (deepest !== undefined && !heads.includes(kin)) return false;
      return rows.some(({ id, down_path }) =>
        down_path.slice(1, -1).includes(kin) && status.get(id) !== 'predeceased'
        && allPredeceased(down_path.slice(down_path.indexOf(kin), -1))
        && (deepest === undefined || down_path[down_path.length - 2] === kin));
    }

    const reasons = [...below.keys()].sort(compareCodePoints)
      .filter((kin) => below.get(kin)!.size > 1 && reachable(kin))
      .map((kin) => ({ code: 'two_lines_of_descent', about: names.get(kin)!,
        message: `${names.get(kin)!} descends from ${who}'s kin by two lines` }));
    for (const [kin, seen] of below) {
      if (seen.size !== 1) continue;
      const [parent] = seen;
      const group = children.get(parent) ?? [];
      group.push({ id: kin, status: status.get(kin)! });
      children.set(parent, group);
    }
    for (const group of children.values()) group.sort((a, b) => compareCodePoints(a.id, b.id));
    return { children, reasons };
  }

  function reached(children: Map<string, Kin[]>, parent: string, depth?: number): string[] {
    const out: string[] = [];
    for (const kin of children.get(parent) ?? []) {
      out.push(kin.id);
      if (kin.status === 'predeceased' && (depth === undefined || depth > 1)) {
        out.push(...reached(children, kin.id, depth === undefined ? undefined : depth - 1));
      }
    }
    return out;
  }

  function halfHeads(heads: string[], up: number): Map<string, string> {
    const half = new Map<string, string>();
    for (const head of heads) {
      const sideways = rows.filter((row) => row.id === head && rise(row) === up && fall(row) === 1);
      const via = new Set(sideways.map(({ up_path }) => up === 2 ? up_path[up_path.length - 2] : decedent));
      const shared = new Set(sideways.map(({ down_path }) => down_path[0]));
      for (const person of [...via].sort(compareCodePoints)) {
        const own = up === 2 ? parentsOf.get(person) ?? new Set<string>() : new Set(parents);
        if (own.size === 2 && [...own].filter((id) => shared.has(id)).length === 1) half.set(head, person);
      }
    }
    return half;
  }

  function halfPaths(shares: PlannedShare[], heads: string[], children: Map<string, Kin[]>,
    halves: Map<string, string>): Map<string, HalfBlood> {
    const half = new Map<string, HalfBlood>();
    for (const { heir } of shares) {
      const head = heads.find((head) => heir === head || reached(children, head).includes(heir));
      if (head !== undefined && halves.has(head)) half.set(heir, [head, halves.get(head)!]);
    }
    return half;
  }

  const siblings = at(1, 1);
  const { children, reasons } = tree(1, siblings);
  if (reasons.length) return reasons;
  const blockedSiblings = blocked(reached(children, ''), status, names, who);
  if (blockedSiblings.length) return blockedSiblings;
  if (liveLines('', children).length) {
    const shares: PlannedShare[] = [];
    function give(parent: string, amount: Share, quote_id: string) {
      const heirs = liveLines(parent, children);
      for (const kin of heirs) {
        const share = reducedShare(amount.num, amount.den * BigInt(heirs.length));
        if (kin.status === 'survives') shares.push({ heir: kin.id, share, quote_id });
        else give(kin.id, share, quote_id);
      }
    }

    const roots = children.get('')!;
    if (roots.some((kin) => kin.status === 'survives')) {
      give('', reducedShare(1n, 1n), SIBLINGS);
    } else {
      const nieces = roots.flatMap((sibling) => liveLines(sibling.id, children));
      for (const kin of nieces) {
        const part = reducedShare(1n, BigInt(nieces.length));
        if (kin.status === 'survives') shares.push({ heir: kin.id, share: part, quote_id: NIECES_AND_NEPHEWS });
        else give(kin.id, part, NIECES_AND_NEPHEWS);
      }
    }
    return done(shares, halfPaths(shares, siblings, children, halfHeads(siblings, 1)));
  }

  const blockedGrandparents = blocked(grandparents, status, names, who);
  if (blockedGrandparents.length) return blockedGrandparents;
  const aliveGrandparents = grandparents.filter((id) => status.get(id) === 'survives');
  if (aliveGrandparents.length) return done(equal(aliveGrandparents, GRANDPARENTS));

  const uncles = at(2, 1).filter((id) => !parents.includes(id));
  const { children: cousinTree, reasons: uncleReasons } = tree(2, uncles, 2);
  if (uncleReasons.length) return uncleReasons;
  const blockedUncles = blocked(reached(cousinTree, '', 2), status, names, who);
  if (blockedUncles.length) return blockedUncles;
  const halves = halfHeads(uncles, 2);
  const survivingChildren = (id: string) => (cousinTree.get(id) ?? []).filter((kin) => kin.status === 'survives');
  if (uncles.some((id) => status.get(id) === 'survives')) {
    const shares: PlannedShare[] = [];
    const heads = uncles.filter((id) => status.get(id) === 'survives' || survivingChildren(id).length > 0);
    for (const head of heads) {
      const part = reducedShare(1n, BigInt(heads.length));
      if (status.get(head) === 'survives') {
        shares.push({ heir: head, share: part, quote_id: UNCLES_AND_AUNTS });
        continue;
      }
      const takers = survivingChildren(head);
      const share = reducedShare(part.num, part.den * BigInt(takers.length));
      for (const { id } of takers) shares.push({ heir: id, share, quote_id: UNCLES_AND_AUNTS });
    }
    return done(shares, halfPaths(shares, uncles, cousinTree, halves));
  }
  const cousins = [...new Set(uncles.flatMap((id) => survivingChildren(id).map((kin) => kin.id)))].sort(compareCodePoints);
  if (cousins.length) {
    const shares = equal(cousins, FIRST_COUSINS);
    return done(shares, halfPaths(shares, uncles, cousinTree, halves));
  }

  // For the remaining relatives, keep the first shortest path in query order.
  const shortest = new Map<string, KinRow>();
  for (const row of rows) {
    const previous = shortest.get(row.id);
    if (!previous || distance(row) < distance(previous)) shortest.set(row.id, row);
  }
  const survivors = [...shortest.keys()].filter((id) => status.get(id) === 'survives');
  let nearest = Infinity;
  for (const id of survivors) nearest = Math.min(nearest, distance(shortest.get(id)!));
  const doubtful = [...shortest.keys()].filter((id) =>
    BLOCKING.has(status.get(id)!) && distance(shortest.get(id)!) <= nearest).sort(compareCodePoints);
  const blockedRemote = blocked(doubtful, status, names, who);
  if (blockedRemote.length) return blockedRemote;
  if (!survivors.length) {
    return [{ code: 'no_heirs_in_scope', about: null,
      message: `no spouse, descendant or other relative in the record survived ${who}` }];
  }
  const takers = survivors.filter((id) => distance(shortest.get(id)!) === nearest).sort(compareCodePoints);
  return {
    shares: equal(takers, REMOTE_DEGREES),
    paths: new Map(takers.map((id) => [id, shortest.get(id)!])),
    halfBlood: new Map(),
  };
}

import { Graph, layout, type EdgeLabel, type GraphLabel, type NodeLabel, type Point } from '@dagrejs/dagre';
import type { FamilyExport } from '../engine/export-types';

const cardWidth = 148;
const cardHeight = 104;
const gap = 14;
const rankGap = 36;
const overlapTolerance = 1;

type Descent = { to: string } & (
  | { kind: 'shared'; from: [string, string] }
  | { kind: 'parent' | 'parent-only'; from: [string] }
);
type FamilyEdge = (Descent | { kind: 'marriage'; from: [string]; to: string }) & { points: Point[] };

function marriageOrder(group: string[], spouses: ReadonlyMap<string, string[]>): string[] {
  if (group.length <= 2) return group;
  const remaining = new Set(group);
  function extend(from: string) {
    const path: string[] = [];
    let next = spouses.get(from)?.find((id) => remaining.has(id));
    while (next !== undefined) {
      remaining.delete(next);
      path.push(next);
      next = spouses.get(next)?.find((id) => remaining.has(id));
    }
    return path;
  }

  const ordered: string[] = [];
  for (const id of group) {
    if (!remaining.delete(id)) continue;
    const left = extend(id);
    ordered.push(...left.reverse(), id, ...extend(id));
  }
  return ordered;
}

function routeDescents(routes: {
  descent: Descent; start: Point; drop: Point; end: Point; through: Point[];
}[]): FamilyEdge[] {
  const buses = new Map<number, Map<string, number>>();
  const verticals = new Map<number, { x: number; low: number; high: number; source: string }[]>();
  function recordVerticals(points: Point[], source: string) {
    for (const [i, end] of points.slice(1).entries()) {
      const start = points[i];
      if (Math.abs(start.x - end.x) > overlapTolerance || Math.abs(start.y - end.y) <= overlapTolerance) continue;
      const bucket = Math.floor(start.x);
      const segments = verticals.get(bucket) ?? [];
      segments.push({ x: start.x, low: Math.min(start.y, end.y), high: Math.max(start.y, end.y), source });
      verticals.set(bucket, segments);
    }
  }

  function busPoint(anchor: Point, y: number, source: string): Point {
    const bucket = Math.floor(anchor.x);
    for (let i = bucket - 1; i <= bucket + 1; i++) {
      const overlaps = verticals.get(i)?.some((segment) => segment.source !== source
        && Math.abs(segment.x - anchor.x) <= overlapTolerance
        && Math.min(segment.high, Math.max(anchor.y, y)) - Math.max(segment.low, Math.min(anchor.y, y)) > overlapTolerance);
      // Keep the card anchor and slant the leg away from the other line.
      if (overlaps) return { x: anchor.x + 2 * overlapTolerance, y };
    }
    return { x: anchor.x, y };
  }

  const paths = routes.map(({ descent, start, drop, end, through }) => ({
    descent, drop, end, through, source: JSON.stringify(descent.from),
    isShort: end.y - drop.y <= rankGap,
    stem: descent.kind === 'shared' ? [start, drop] : [start],
  }));
  // Fix the shared drops and long Dagre paths in place before routing the short paths.
  for (const { source, stem, end, through, isShort } of paths) {
    recordVerticals(isShort ? stem : [...stem, ...through, end], source);
  }
  // Put the shared bus closest to its marriage line and give each source its own height.
  for (const kind of ['shared', 'parent-only', 'parent']) {
    for (const { descent, drop, source, isShort } of paths) {
      if (!isShort || descent.kind !== kind) continue;
      const row = buses.get(drop.y) ?? new Map<string, number>();
      if (!row.has(source)) row.set(source, row.size + 1);
      buses.set(drop.y, row);
    }
  }
  return paths.map(({ descent, source, stem, drop, end, through, isShort }) => {
    if (!isShort) return { ...descent, points: [...stem, ...through, end] };
    const row = buses.get(drop.y)!;
    const y = drop.y + (end.y - drop.y) * row.get(source)! / (row.size + 1);
    const elbows = [busPoint(drop, y, source), busPoint(end, y, source)];
    recordVerticals([drop, ...elbows, end], source);
    return { ...descent, points: [...stem, ...elbows, end] };
  });
}

export function layoutFamily({ people, child_of, married }: FamilyExport['facts']) {
  const groups = new Map(people.map(({ id }) => [id, [id]]));
  const spouses = new Map<string, string[]>();
  // A connected set of spouses occupies one wide layout node.
  for (const { a, b } of married) {
    spouses.set(a, [...spouses.get(a) ?? [], b]);
    spouses.set(b, [...spouses.get(b) ?? [], a]);
    const left = groups.get(a)!;
    const right = groups.get(b)!;
    if (left === right) continue;
    const union = [...left, ...right];
    for (const id of union) groups.set(id, union);
  }
  const uniqueGroups = new Set(groups.values());
  const columns = new Map<string, number>();
  for (const group of uniqueGroups) {
    const ordered = marriageOrder(group, spouses);
    if (ordered !== group) group.splice(0, group.length, ...ordered);
    group.forEach((id, index) => columns.set(id, index));
  }
  const adjacent = (a: string, b: string) => Math.abs(columns.get(a)! - columns.get(b)!) === 1;
  const laneCounts = new Map<string[], number>();
  let maxLanes = 0;
  const marriageLanes = married.map(({ a, b }) => {
    if (adjacent(a, b)) return 0;
    const group = groups.get(a)!;
    const lane = (laneCounts.get(group) ?? 0) + 1;
    laneCounts.set(group, lane);
    maxLanes = Math.max(maxLanes, lane);
    return lane;
  });
  const laneGap = Math.min(gap / 2, rankGap / (maxLanes + 1));
  const graph = new Graph<GraphLabel, NodeLabel, EdgeLabel>({ multigraph: true })
    .setGraph({ rankdir: 'TB', ranksep: rankGap, nodesep: gap, marginx: 6, marginy: 6 + maxLanes * laneGap });
  for (const group of uniqueGroups) {
    graph.setNode(group[0], { width: group.length * (cardWidth + gap) - gap, height: cardHeight });
  }
  const parents = new Map<string, Set<string>>();
  for (const { parent, child } of child_of) {
    const family = parents.get(child) ?? new Set<string>();
    family.add(parent);
    parents.set(child, family);
  }
  const parentLinks = child_of.map(({ parent, child }) => {
    const partners = spouses.get(parent) ?? [];
    const coParents = partners.filter((partner) => parents.get(child)!.has(partner));
    return { parent, child, coParents };
  });
  const parentsWithSharedChildren = new Set(parentLinks
    .filter(({ coParents }) => coParents.length > 0)
    .map(({ parent }) => parent));
  const descents = new Map<string, Descent>();
  function connect(descent: Descent) {
    const from = groups.get(descent.from[0])![0];
    const to = groups.get(descent.to)![0];
    if (from === to) return;
    const name = JSON.stringify([descent.from, descent.to]);
    descents.set(name, descent);
    graph.setEdge(from, to, { points: [] }, name);
  }
  for (const { parent, child, coParents } of parentLinks) {
    if (!coParents.length || coParents.some((partner) => !adjacent(parent, partner))) {
      const kind = !coParents.length && parentsWithSharedChildren.has(parent) ? 'parent-only' : 'parent';
      connect({ kind, from: [parent], to: child });
    }
    for (const partner of coParents) {
      if (parent < partner && adjacent(parent, partner)) connect({ kind: 'shared', from: [parent, partner], to: child });
    }
  }
  layout(graph);

  const positions = new Map<string, { id: string; x: number; y: number }>();
  const rows = new Map<number, { id: string; x: number; y: number }[]>();
  for (const group of uniqueGroups) {
    const { x, y, width } = graph.node(group[0])!;
    if (x === undefined || y === undefined) throw new Error(`No family layout position for ${group[0]}.`);
    const row = rows.get(y) ?? [];
    group.forEach((id, i) => {
      const card = { id, x: x - (width - cardWidth) / 2 + i * (cardWidth + gap), y };
      row.push(card);
      positions.set(id, card);
    });
    rows.set(y, row);
  }

  const edges = routeDescents(graph.edges().map((edge) => {
    const descent = descents.get(edge.name!)!;
    const parent = positions.get(descent.from[0])!;
    const child = positions.get(descent.to)!;
    const x = descent.kind === 'shared' ? (parent.x + positions.get(descent.from[1])!.x) / 2 : parent.x;
    const drop = { x, y: parent.y + cardHeight / 2 };
    return {
      descent, drop, start: descent.kind === 'shared' ? { x, y: parent.y } : drop,
      end: { x: child.x, y: child.y - cardHeight / 2 },
      through: graph.edge(edge)?.points?.slice(1, -1) ?? [],
    };
  }));
  for (const [index, { a, b }] of married.entries()) {
    const start = positions.get(a)!;
    const end = positions.get(b)!;
    const lane = marriageLanes[index];
    const top = start.y - cardHeight / 2;
    const above = top - lane * laneGap;
    const points: Point[] = lane
      ? [{ x: start.x, y: top }, { x: start.x, y: above }, { x: end.x, y: above }, { x: end.x, y: top }]
      : [{ x: start.x, y: start.y }, { x: end.x, y: end.y }];
    edges.push({ kind: 'marriage', from: [a], to: b, points });
  }
  const generations = [...rows].sort(([a], [b]) => a - b).map(([, row]) => row.sort((a, b) => a.x - b.x));
  return { width: graph.graph().width ?? 0, height: graph.graph().height ?? 0,
    cardWidth, cardHeight, generations, edges };
}

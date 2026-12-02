import { Graph, layout, type EdgeLabel, type GraphLabel, type NodeLabel, type Point } from '@dagrejs/dagre';
import type { FamilyExport } from '../engine/export-types';

const cardWidth = 148;
const cardHeight = 104;
const gap = 14;

export function layoutFamily({ people, child_of, married }: FamilyExport['facts']) {
  const groups = new Map(people.map(({ id }) => [id, [id]]));
  // A couple occupies one wide layout node. Its cards stay adjacent on the same row.
  for (const { a, b } of married) {
    const left = groups.get(a)!;
    const right = groups.get(b)!;
    if (left === right) continue;
    const union = [...left, ...right];
    for (const id of union) groups.set(id, union);
  }
  const graph = new Graph<GraphLabel, NodeLabel, EdgeLabel>({ multigraph: true })
    .setGraph({ rankdir: 'TB', ranksep: 36, nodesep: gap, marginx: 6, marginy: 6 })
    .setDefaultEdgeLabel(() => ({ points: [] }));
  for (const group of new Set(groups.values())) {
    graph.setNode(group[0], { width: group.length * (cardWidth + gap) - gap, height: cardHeight });
  }
  for (const { parent, child } of child_of) {
    const from = groups.get(parent)![0];
    const to = groups.get(child)![0];
    if (from !== to) graph.setEdge(from, to, { points: [] }, JSON.stringify([parent, child]));
  }
  layout(graph);

  const positions = new Map<string, { id: string; x: number; y: number }>();
  const rows = new Map<number, { id: string; x: number; y: number }[]>();
  for (const group of new Set(groups.values())) {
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

  const edges = graph.edges().map((edge) => {
    const [parent, child] = JSON.parse(edge.name!) as [string, string];
    const start = positions.get(parent)!;
    const end = positions.get(child)!;
    const top = { x: start.x, y: start.y + cardHeight / 2 };
    const bottom = { x: end.x, y: end.y - cardHeight / 2 };
    const middle = (top.y + bottom.y) / 2;
    const points = bottom.y - top.y <= 36
      ? [{ x: top.x, y: middle }, { x: bottom.x, y: middle }]
      : graph.edge(edge)?.points?.slice(1, -1) ?? [];
    return { from: parent, to: child, points: [top, ...points, bottom] };
  });
  for (const { a, b } of married) {
    const start = positions.get(a)!;
    const end = positions.get(b)!;
    const points: Point[] = [{ x: start.x, y: start.y }, { x: end.x, y: end.y }];
    edges.push({ from: a, to: b, points });
  }
  const generations = [...rows].sort(([a], [b]) => a - b).map(([, row]) => row.sort((a, b) => a.x - b.x));
  return { width: graph.graph().width ?? 0, height: graph.graph().height ?? 0,
    cardWidth, cardHeight, generations, edges };
}

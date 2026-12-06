import type { DiagramEdge, DiagramNode } from './share-diamond';

function record(value: unknown): Record<string, unknown> | undefined {
  return value !== null && typeof value === 'object' && !Array.isArray(value)
    ? value as Record<string, unknown> : undefined;
}

function pathNode(value: unknown) {
  const node = record(value);
  if (node?.kind !== 'node' || typeof node.id !== 'bigint' || !Array.isArray(node.labels)
    || !node.labels.every((label: unknown) => typeof label === 'string')) return undefined;
  const properties = record(node.properties);
  if (!properties) return undefined;
  const label = [properties.name, properties.id, node.labels.join(' ')]
    .find((text): text is string => typeof text === 'string' && text.trim() !== '') ?? String(node.id);
  return { id: node.id, label, kind: node.labels.includes('Tract') ? 'tract' as const : 'person' as const };
}

// Relate sends a path as alternating node and relationship records. A one-node path has
// the same shape as a list of one node, so keep its regular table display.
export function readQueryPath(value: unknown) {
  if (!Array.isArray(value) || value.length < 3 || value.length % 2 === 0) return undefined;
  let previous = pathNode(value[0]);
  if (!previous) return undefined;
  const nodes: (DiagramNode & { graphId: string })[] = [
    { id: '0', graphId: String(previous.id), label: previous.label, kind: previous.kind },
  ];
  const edges: (DiagramEdge & { relationshipId: string })[] = [];
  const text = [`(${previous.label})`];
  const description: string[] = [];

  for (let i = 1; i < value.length; i += 2) {
    const next = pathNode(value[i + 1]);
    const relationship = record(value[i]);
    if (!next || relationship?.kind !== 'relationship' || typeof relationship.id !== 'bigint'
      || typeof relationship.type !== 'string') return undefined;
    const properties = record(relationship.properties);
    if (!properties) return undefined;

    const { start_node, end_node, type } = relationship;
    const forward = start_node === previous.id && end_node === next.id;
    if (!forward && !(start_node === next.id && end_node === previous.id)) return undefined;
    const { num, den } = properties;
    const share = typeof num === 'bigint' && typeof den === 'bigint' ? ` ${num}/${den}` : '';
    const label = `${type}${share}`;
    const id = String(nodes.length);
    // Use the position so each visit to a node gets its own box.
    edges.push({ from: nodes[nodes.length - 1].id, to: id, relationshipId: String(relationship.id), label, held: type === 'HELD',
      arrow: forward ? 'forward' : 'backward' });
    nodes.push({ id, graphId: String(next.id), label: next.label, kind: next.kind });
    text.push(forward ? `-[:${label}]->` : `<-[:${label}]-`, `(${next.label})`);
    const [source, target] = forward ? [previous.label, next.label] : [next.label, previous.label];
    description.push(type === 'HELD' ? `${source} held${share} of ${target}`
      : type === 'PASSED_TO' ? `${source} passed${share} to ${target}`
      : `${source} to ${target} by ${type.toLowerCase().replaceAll('_', ' ')}${share}`);
    previous = next;
  }
  return { nodes, edges, text: text.join(''), label: description.join('. ') };
}

export type QueryPath = NonNullable<ReturnType<typeof readQueryPath>>;

export function mergeQueryPaths(paths: Iterable<QueryPath>) {
  const nodes = new Map<string, DiagramNode>();
  const edges = new Map<string, DiagramEdge>();
  for (const path of paths) {
    const ids = new Map<string, string>();
    for (const { id, graphId, label, kind } of path.nodes) {
      ids.set(id, graphId);
      nodes.set(graphId, { id: graphId, label, kind });
    }
    for (const { from, to, relationshipId, label, held, arrow } of path.edges) {
      if (edges.has(relationshipId)) continue;
      // Use the relationship's direction even when a path visits its endpoints in reverse.
      const [start, end] = arrow === 'backward' ? [to, from] : [from, to];
      edges.set(relationshipId, { id: relationshipId, from: ids.get(start)!, to: ids.get(end)!, label, held, arrow: 'forward' });
    }
  }
  return { nodes: [...nodes.values()], edges: [...edges.values()] };
}

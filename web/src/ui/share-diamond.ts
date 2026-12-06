import { Graph, layout, type EdgeLabel, type GraphLabel, type NodeLabel, type Point } from '@dagrejs/dagre';
import type { PathLine } from '../engine/paths';
import type { Share } from '../engine/rational';
import { fraction } from './path-text';

// The share diamond: one owner's lines of descent drawn as one graph. Two lines that meet at a
// person, such as J. C. Reed's 1/2 from J. J. Reed and 1/8 through Rachel Norman Reed, are the thing
// a list of lines cannot show. The drawing is decorative; the lines below it stay the accessible form.

// Monospace text at the drawing's 12px: about 0.6em a character. The page measures the rendered
// text (ShareDiamond); this estimate is for tests and for a page that cannot measure.
const charWidth = 7.2;
const lineHeight = 16;
const pad = 8;
const maxChars = 22;
const maxWidth = maxChars * charWidth;

// The width in px of a line of the drawing's text.
export type Measure = (text: string) => number;

export type DiamondNode = { id: string; x: number; y: number; width: number; height: number; text: string[];
  kind: 'tract' | 'person' | 'owner' };
export type DiagramNode = Pick<DiamondNode, 'id' | 'kind'> & { label: string };
// Characters, not UTF-16 code units, so a name outside the Basic Multilingual Plane is never cut
// in half.
const chars = (text: string) => Array.from(text);
export const estimate: Measure = (text) => chars(text).length * charWidth;

export type DiagramEdge = { id?: string; from: string; to: string; label: string; held: boolean; arrow?: 'forward' | 'backward' };
type DiamondEdge = DiagramEdge & { points: Point[]; labelX: number; labelY: number; labelWidth: number };
export type Diamond = { width: number; height: number; nodes: DiamondNode[]; edges: DiamondEdge[] };

// A word wider than a line, cut by whole characters into pieces that each fit (one character at
// least).
function cut(word: string, measure: Measure) {
  const pieces: string[] = [];
  let piece = '';
  for (const letter of chars(word)) {
    if (piece && measure(piece + letter) > maxWidth) {
      pieces.push(piece);
      piece = '';
    }
    piece += letter;
  }
  return piece ? [...pieces, piece] : pieces;
}

// Words onto lines no wider than maxWidth as measured, a longer word cut to fit.
export function wrapWords(text: string, measure: Measure = estimate) {
  const lines: string[] = [];
  for (const word of text.split(/\s+/).filter(Boolean).flatMap((part) => cut(part, measure))) {
    const last = lines.at(-1);
    if (last !== undefined && measure(`${last} ${word}`) <= maxWidth) lines[lines.length - 1] = `${last} ${word}`;
    else lines.push(word);
  }
  return lines;
}

function box(text: string[], measure: Measure) {
  return { width: Math.max(...text.map(measure)) + 2 * pad, height: text.length * lineHeight + pad };
}

// The tract's node id cannot be a person id: person ids never hold a NUL.
const tractNode = '\u0000tract';

export function layoutPathDiagram(nodes: DiagramNode[], edges: DiagramEdge[], measure: Measure = estimate): Diamond {
  const graph = new Graph<GraphLabel, NodeLabel, EdgeLabel>({ multigraph: true })
    .setGraph({ rankdir: 'TB', ranksep: 30, nodesep: 20, edgesep: 12, marginx: 2, marginy: 2 });
  const text = new Map<string, string[]>();
  for (const { id, label } of nodes) {
    const wrapped = wrapWords(label, measure);
    text.set(id, wrapped);
    graph.setNode(id, box(wrapped, measure));
  }
  for (const { id, from, to, label } of edges) {
    graph.setEdge(from, to, { width: measure(label) + 4, height: lineHeight, labelpos: 'c' }, id);
  }
  layout(graph);
  const { width, height } = graph.graph();
  return {
    width: width!,
    height: height!,
    nodes: nodes.map(({ id, kind }) => {
      const { x, y, width, height } = graph.node(id)!;
      if (x === undefined || y === undefined) throw new Error(`No diamond position for ${id}.`);
      return { id, x, y, width, height, text: text.get(id)!, kind };
    }),
    edges: edges.map((entry) => {
      const { points, x, y } = graph.edge(entry.from, entry.to, entry.id)!;
      return { ...entry, points: points ?? [], labelX: x!, labelY: y!, labelWidth: measure(entry.label) + 4 };
    }),
  };
}

export function layoutDiamond({ tract, owner, total, lines, names, measure }: {
  tract: string; owner: string; total: Share; lines: PathLine[]; names: ReadonlyMap<string, string>; measure?: Measure;
}): Diamond {
  const nodes = new Map<string, DiagramNode>();
  const edges = new Map<string, DiagramEdge>();
  const name = (id: string) => names.get(id) ?? id;
  function node(id: string, label: string, kind: DiamondNode['kind']) {
    if (!nodes.has(id)) nodes.set(id, { id, label, kind });
  }
  // The owner's node carries the sum the lines meet in.
  node(owner, `${name(owner)} ${fraction(total)}`, 'owner');
  node(tractNode, tract, 'tract');
  function edge(from: string, to: string, label: string, held: boolean) {
    const key = JSON.stringify([from, to]);
    if (edges.has(key)) return;
    edges.set(key, held ? { from, to, label, held } : { from, to, label, held, arrow: 'forward' });
  }
  for (const { start, initial, steps } of lines) {
    node(start, name(start), 'person');
    edge(tractNode, start, `HELD ${fraction(initial)}`, true);
    for (const { from, to, share } of steps) {
      node(to, name(to), 'person');
      edge(from, to, fraction(share), false);
    }
  }
  return layoutPathDiagram([...nodes.values()], [...edges.values()], measure);
}

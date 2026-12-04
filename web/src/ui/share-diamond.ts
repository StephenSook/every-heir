import { Graph, layout, type EdgeLabel, type GraphLabel, type NodeLabel, type Point } from '@dagrejs/dagre';
import type { PathLine } from '../engine/paths';
import type { Share } from '../engine/rational';
import { fraction } from './path-text';

// The share diamond: one owner's lines of descent drawn as one graph. Two lines that meet at a
// person, such as J. C. Reed's 1/2 from J. J. Reed and 1/8 through Rachel Norman Reed, are the thing
// a list of lines cannot show. The drawing is decorative; the lines below it stay the accessible form.

// Monospace text at the drawing's 12px: about 0.6em a character.
const charWidth = 7.2;
const lineHeight = 16;
const pad = 8;
const maxChars = 22;

export type DiamondNode = { id: string; x: number; y: number; width: number; height: number; text: string[];
  kind: 'tract' | 'person' | 'owner' };
export type DiamondEdge = { from: string; to: string; label: string; held: boolean; points: Point[];
  labelX: number; labelY: number; labelWidth: number };
export type Diamond = { width: number; height: number; nodes: DiamondNode[]; edges: DiamondEdge[] };

// Characters, not UTF-16 code units, so a name outside the Basic Multilingual Plane is never cut
// in half.
const chars = (text: string) => Array.from(text);

// Words onto lines of at most maxChars characters, a longer word cut to fit.
export function wrapWords(text: string) {
  const words = text.split(/\s+/).filter(Boolean).flatMap((word) => {
    const letters = chars(word);
    return Array.from({ length: Math.ceil(letters.length / maxChars) },
      (_, index) => letters.slice(index * maxChars, (index + 1) * maxChars).join(''));
  });
  const lines: string[] = [];
  for (const word of words) {
    const last = lines.at(-1);
    if (last !== undefined && chars(last).length + 1 + chars(word).length <= maxChars) lines[lines.length - 1] = `${last} ${word}`;
    else lines.push(word);
  }
  return lines;
}

function box(text: string[]) {
  return { width: Math.max(...text.map((line) => chars(line).length)) * charWidth + 2 * pad, height: text.length * lineHeight + pad };
}

// The tract's node id cannot be a person id: person ids never hold a NUL.
const tractNode = '\u0000tract';

export function layoutDiamond({ tract, owner, total, lines, names }: {
  tract: string; owner: string; total: Share; lines: PathLine[]; names: ReadonlyMap<string, string>;
}): Diamond {
  const graph = new Graph<GraphLabel, NodeLabel, EdgeLabel>()
    .setGraph({ rankdir: 'TB', ranksep: 30, nodesep: 20, edgesep: 12, marginx: 2, marginy: 2 });
  const text = new Map<string, string[]>();
  const kinds = new Map<string, DiamondNode['kind']>();
  const name = (id: string) => names.get(id) ?? id;
  function node(id: string, words: string, kind: DiamondNode['kind']) {
    if (text.has(id)) return;
    const wrapped = wrapWords(words);
    text.set(id, wrapped);
    kinds.set(id, kind);
    graph.setNode(id, box(wrapped));
  }
  // The owner's node carries the sum the lines meet in.
  node(owner, `${name(owner)} ${fraction(total)}`, 'owner');
  node(tractNode, tract, 'tract');
  const edges = new Map<string, Pick<DiamondEdge, 'from' | 'to' | 'label' | 'held'>>();
  function edge(from: string, to: string, label: string, held: boolean) {
    const key = JSON.stringify([from, to]);
    if (edges.has(key)) return;
    edges.set(key, { from, to, label, held });
    graph.setEdge(from, to, { width: chars(label).length * charWidth + 4, height: lineHeight, labelpos: 'c' });
  }
  for (const { start, initial, steps } of lines) {
    node(start, name(start), 'person');
    edge(tractNode, start, `HELD ${fraction(initial)}`, true);
    for (const { from, to, share } of steps) {
      node(to, name(to), 'person');
      edge(from, to, fraction(share), false);
    }
  }
  layout(graph);
  const { width, height } = graph.graph();
  return {
    width: width!,
    height: height!,
    nodes: [...text].map(([id, words]) => {
      const { x, y, width, height } = graph.node(id)!;
      if (x === undefined || y === undefined) throw new Error(`No diamond position for ${id}.`);
      return { id, x, y, width, height, text: words, kind: kinds.get(id)! };
    }),
    edges: [...edges.values()].map((entry) => {
      const { points, x, y } = graph.edge(entry.from, entry.to)!;
      return { ...entry, points: points ?? [], labelX: x!, labelY: y!, labelWidth: chars(entry.label).length * charWidth + 4 };
    }),
  };
}

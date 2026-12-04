import { useMemo } from 'preact/hooks';
import type { Point } from '@dagrejs/dagre';
import type { PathLine } from '../engine/paths';
import type { Share } from '../engine/rational';
import { layoutDiamond } from './share-diamond';

// The arrowhead at the end of a PASSED_TO line, drawn as a polygon so no marker id is shared.
function arrowhead(points: Point[]) {
  const [from, to] = points.slice(-2);
  if (!from || !to) return '';
  const length = Math.hypot(to.x - from.x, to.y - from.y) || 1;
  const [dx, dy] = [(to.x - from.x) / length, (to.y - from.y) / length];
  const back = { x: to.x - dx * 8, y: to.y - dy * 8 };
  return [to, { x: back.x - dy * 4, y: back.y + dx * 4 }, { x: back.x + dy * 4, y: back.y - dx * 4 }]
    .map(({ x, y }) => `${x},${y}`).join(' ');
}

// The owner's lines drawn as one graph above the lists: hidden from screen readers, which read the
// same lines, shares and sum in the lists below.
export function ShareDiamond({ tract, owner, total, lines, names }: {
  tract: string; owner: string; total: Share; lines: PathLine[]; names: ReadonlyMap<string, string>;
}) {
  const { width, height, nodes, edges } = useMemo(() => layoutDiamond({ tract, owner, total, lines, names }),
    [tract, owner, total, lines, names]);
  return <svg class="share-diamond" data-share-diamond viewBox={`0 0 ${width} ${height}`} width={width}
    aria-hidden="true" focusable="false">
    {edges.map(({ from, to, label, held, points, labelX, labelY }) => <g key={`${from}>${to}`}
      data-diamond-edge={held ? `held ${to}` : `${from} ${to}`} class={held ? 'diamond-held' : 'diamond-passed'}>
      <polyline points={points.map(({ x, y }) => `${x},${y}`).join(' ')} />
      {!held && <polygon points={arrowhead(points)} />}
      <rect class="diamond-label-bg" x={labelX - (label.length * 3.6 + 2)} y={labelY - 8} width={label.length * 7.2 + 4} height={16} />
      <text x={labelX} y={labelY + 4}>{label}</text>
    </g>)}
    {nodes.map(({ id, x, y, width, height, text, kind }) => <g key={id} class={`diamond-${kind}`}
      data-diamond-node={kind === 'tract' ? 'tract' : id}>
      <rect x={x - width / 2} y={y - height / 2} width={width} height={height} />
      {text.map((line, index) => <text key={index} x={x} y={y - height / 2 + 16 + index * 16}>{line}</text>)}
    </g>)}
  </svg>;
}

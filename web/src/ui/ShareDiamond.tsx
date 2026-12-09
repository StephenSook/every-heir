import { useEffect, useMemo, useState } from 'preact/hooks';
import type { Point } from '@dagrejs/dagre';
import type { PathLine, PathStep } from '../engine/paths';
import type { Share } from '../engine/rational';
import { estimate, layoutDiamond, type Diamond, type Measure } from './share-diamond';

// Measures text as the drawing renders it (12px of the page's mono font, weight 500), so a wide
// script gets a box as wide as its rendered name.
function renderedWidth(): Measure {
  const context = document.createElement('canvas').getContext('2d');
  if (!context) return estimate;
  const mono = getComputedStyle(document.documentElement).getPropertyValue('--mono').trim() || 'monospace';
  context.font = `500 12px ${mono}`;
  return (text) => Math.ceil(context.measureText(text).width);
}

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

export function useDiagramMeasure() {
  // Measured again once the page's fonts have loaded.
  const [fonts, setFonts] = useState(0);
  useEffect(() => {
    let live = true;
    void document.fonts?.ready.then(() => { if (live) setFonts(1); });
    return () => { live = false; };
  }, []);
  return useMemo(renderedWidth, [fonts]);
}

type Highlight = Pick<PathStep, 'from' | 'to'> | 'all';

export function PathDiagram({ drawing: { width, height, nodes, edges }, label, highlight }: {
  drawing: Diamond; label?: string; highlight?: Highlight;
}) {
  return <svg class="share-diamond" data-share-diamond viewBox={`0 0 ${width} ${height}`} width={width}
    {...(label ? { role: 'img', 'aria-label': label } : { 'aria-hidden': 'true' })} focusable="false">
    {edges.map(({ id, from, to, label, held, arrow, points, labelX, labelY, labelWidth }) => <g key={id ?? `${from}>${to}`}
      data-highlighted={!held && (highlight === 'all' || (highlight?.from === from && highlight.to === to)) ? '' : undefined}
      data-diamond-edge={held ? `held ${to}` : `${from} ${to}`} class={held ? 'diamond-held' : 'diamond-passed'}>
      <polyline points={points.map(({ x, y }) => `${x},${y}`).join(' ')} />
      {arrow && <polygon points={arrowhead(arrow === 'backward' ? [...points].reverse() : points)} />}
      <rect class="diamond-label-bg" x={labelX - labelWidth / 2} y={labelY - 8} width={labelWidth} height={16} />
      <text x={labelX} y={labelY + 4}>{label}</text>
    </g>)}
    {nodes.map(({ id, x, y, width, height, text, kind }) => <g key={id} class={`diamond-${kind}`}
      data-diamond-node={kind === 'tract' ? 'tract' : id}>
      <rect x={x - width / 2} y={y - height / 2} width={width} height={height} />
      {text.map((line, index) => <text key={index} x={x} y={y - height / 2 + 16 + index * 16}>{line}</text>)}
    </g>)}
  </svg>;
}

// The owner's lists below the drawing give screen readers the same lines, shares and sum.
export function ShareDiamond({ tract, owner, total, lines, names, highlight }: {
  tract: string; owner: string; total: Share; lines: PathLine[]; names: ReadonlyMap<string, string>; highlight?: Highlight;
}) {
  const measure = useDiagramMeasure();
  const drawing = useMemo(() => layoutDiamond({ tract, owner, total, lines, names, measure }),
    [tract, owner, total, lines, names, measure]);
  return <PathDiagram drawing={drawing} highlight={highlight} />;
}

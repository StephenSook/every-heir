import { useLayoutEffect, useMemo, useRef, useState } from 'preact/hooks';
import type { FamilyExport } from '../engine/export-types';
import type { Holding } from '../engine/verify';
import { layoutFamily } from './family-layout';
import type { LandPattern } from './land-layout';

const minChartScale = 0.75;

export function FamilyCards({ facts, asof, rows, patterns, selected, highlighted, replayHighlighted, choose, newHeir, looped }: {
  facts: FamilyExport['facts'];
  asof: string;
  rows: Holding[];
  patterns: ReadonlyMap<string, LandPattern>;
  selected?: string;
  newHeir?: string;
  highlighted: ReadonlySet<string>;
  replayHighlighted: ReadonlySet<string>;
  // People on the loop a refused edit would close.
  looped?: ReadonlySet<string>;
  choose?: (owner: string, button: HTMLButtonElement) => void;
}) {
  const container = useRef<HTMLDivElement>(null);
  const [desktop, setDesktop] = useState(false);
  const [panelWidth, setPanelWidth] = useState(0);
  const [expanded, setExpanded] = useState<ReadonlySet<number>>(() => new Set());
  const chart = useMemo(() => layoutFamily(facts), [facts]);
  const people = useMemo(() => new Map(facts.people.map((person) => [person.id, person])), [facts]);
  const shares = new Map(rows.map((holding) => [holding.owner, holding]));
  const folded = facts.people.length > 300;
  const diagram = desktop && !folded;
  const scale = chart.width > panelWidth ? Math.max(minChartScale, panelWidth / chart.width) : 1;
  useLayoutEffect(() => {
    const element = container.current!;
    const media = matchMedia('(min-width: 900px)');
    const updateDesktop = () => setDesktop(media.matches);
    updateDesktop();
    media.addEventListener('change', updateDesktop);
    setPanelWidth(element.getBoundingClientRect().width);
    const observer = new ResizeObserver(([entry]) => setPanelWidth(entry.contentRect.width));
    observer.observe(element);
    return () => {
      media.removeEventListener('change', updateDesktop);
      observer.disconnect();
    };
  }, []);

  return <section class="family" aria-label="Family">
    <h2 class="panel-heading">Family</h2>
    <div ref={container} class={diagram ? 'family-chart-scroll' : undefined}>
      <div class={diagram ? 'family-chart' : 'family-list'}
        style={diagram ? { width: chart.width, height: chart.height, zoom: scale } : undefined}>
        {diagram && <svg class="family-edges" viewBox={`0 0 ${chart.width} ${chart.height}`} aria-hidden="true">
          {chart.edges.map(({ from, to, kind, points }, i) => {
            const active = highlighted.has(to) && from.some((parent) => highlighted.has(parent))
              || replayHighlighted.has(to) && from.some((parent) => replayHighlighted.has(parent));
            const classes = [kind === 'parent-only' && 'line-parent-only', active && 'line-active'];
            return <polyline key={i} class={classes.filter(Boolean).join(' ')}
              points={points.map(({ x, y }) => `${x},${y}`).join(' ')} />;
          })}
        </svg>}
        {chart.generations.map((generation, i) => {
          const label = `Generation ${i + 1}, ${generation.length} ${generation.length === 1 ? 'person' : 'people'}`;
          const open = expanded.has(i);
          const cards = (!folded || open) && <ul role="list" aria-label={label}>
              {generation.map(({ id, x, y }) => {
                const person = people.get(id)!;
                const holding = shares.get(id);
                const dead = !!person.died_to && person.died_to <= asof;
                const born = person.born_to && person.born_to <= asof ? person.born_to.slice(0, 4) : null;
                const years = [born && `b. ${born}`, dead && `d. ${person.died_to!.slice(0, 4)}`].filter(Boolean);
                return <li key={id} style={diagram
                  ? { left: x - chart.cardWidth / 2, top: y - chart.cardHeight / 2, width: chart.cardWidth, height: chart.cardHeight }
                  : undefined}>
                  <button type="button" disabled={!choose} aria-expanded={selected === id} data-line={highlighted.has(id) || undefined}
                    data-replay-line={replayHighlighted.has(id) || undefined}
                    data-dead={dead || undefined} data-new-heir={id === newHeir || undefined}
                    data-loop={looped?.has(id) || undefined}
                    data-person={id} onClick={(event) => choose?.(id, event.currentTarget)}>
                    <span>{person.name}</span>
                    {years.length > 0 && <small>{years.join(' · ')}</small>}
                    {(holding || highlighted.has(id) || looped?.has(id)) && <div class="family-card-value">
                      {holding && <span class="family-share">
                        <span class="land-swatch" data-pattern={patterns.get(id)} aria-hidden="true" />
                        <strong>{`${holding.num}/${holding.den}`}</strong>
                      </span>}
                      {highlighted.has(id) && <small>Line</small>}
                      {looped?.has(id) && <small>Loop</small>}
                    </div>}
                  </button>
                </li>;
              })}
          </ul>;
          if (folded) return <details class="record-disclosure" key={i}
            onToggle={(event) => {
              const show = event.currentTarget.open;
              setExpanded((previous) => {
                if (previous.has(i) === show) return previous;
                const next = new Set(previous);
                if (show) next.add(i);
                else next.delete(i);
                return next;
              });
            }}>
            <summary>{label}</summary>
            {cards}
          </details>;
          return <div key={i}>
            {!diagram && <h3>Generation {i + 1}</h3>}
            {cards}
          </div>;
        })}
      </div>
    </div>
    {diagram && chart.edges.some(({ kind }) => kind === 'parent-only') &&
      <p class="family-edge-key">Dashed line: the record names only this parent.</p>}
  </section>;
}

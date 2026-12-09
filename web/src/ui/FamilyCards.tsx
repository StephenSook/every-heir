import type { Point } from '@dagrejs/dagre';
import { Fragment } from 'preact';
import { useId, useLayoutEffect, useMemo, useRef, useState } from 'preact/hooks';
import type { FamilyExport } from '../engine/export-types';
import { leftOutLine, leftOutMark, type LeftOut, type LeftOutReason } from '../engine/left-out';
import type { Share } from '../engine/rational';
import type { Holding } from '../engine/verify';
import { layoutFamily } from './family-layout';
import { fraction } from './path-text';
import type { LandPattern } from './land-layout';

const minChartScale = 0.75;
// The controls that hang below a dead person's card in the chart, in px at any zoom (land.css
// divides each by the zoom): the late-heir + is a square, the What if? a set width so the chart
// knows its box without measuring it, and both sit this far under the card.
const controlSize = 24;
const whatIfWidth = 72;
const controlGap = 2;
// How far past a control the path's band stops, so the band never touches its border.
const knockoutPad = 2;

// One PASSED_TO step on the selected owner's lines: the person who died, the heir, and the step's
// place on its line, so the chart draws the steps in the order the deaths happened.
export type PassedStep = { from: string; to: string; order: number };

// The chart's own lines, walked from the person who died to the heir. A spouse's share follows
// their marriage line. Any other step keeps to the lines of descent, the way inheritance runs, and
// takes a marriage line only when there is no other way: a step between people the chart doesn't
// join directly (a sister to a brother, a grandmother to a grandchild) follows the shortest run of
// those lines, through the cards in between.
function routeSteps({ edges, generations }: ReturnType<typeof layoutFamily>, steps: readonly PassedStep[]) {
  const centers = new Map(generations.flat().map(({ id, x, y }) => [id, { x, y }]));
  type Link = { other: string; points: Point[]; marriage: boolean };
  const links = new Map<string, Link[]>();
  function link(a: string, b: string, points: Point[], marriage: boolean) {
    links.set(a, [...links.get(a) ?? [], { other: b, points, marriage }]);
    links.set(b, [...links.get(b) ?? [], { other: a, points: [...points].reverse(), marriage }]);
  }
  for (const { from, to, kind, points } of edges) {
    if (kind === 'marriage') link(from[0], to, points, true);
    // A shared line starts between the parents. Each parent's run starts at that parent's own card
    // and follows the marriage line to the branch, so the sweep shows which parent passed the share.
    else if (kind === 'shared') for (const parent of from) link(parent, to, [centers.get(parent)!, ...points], false);
    else link(from[0], to, points, false);
  }
  function route(from: string, to: string, marriages: boolean) {
    const previous = new Map<string, { id: string; points: Point[] }>();
    const queue = [from];
    for (let i = 0; i < queue.length && !previous.has(to); i++) {
      for (const { other, points, marriage } of links.get(queue[i]) ?? []) {
        if (other === from || previous.has(other) || marriage && !marriages) continue;
        previous.set(other, { id: queue[i], points });
        queue.push(other);
      }
    }
    if (!previous.has(to)) return undefined;
    const runs: Point[][] = [];
    for (let id = to; id !== from;) {
      const { id: back, points } = previous.get(id)!;
      runs.unshift(points);
      id = back;
    }
    return runs.flat();
  }
  return steps.flatMap(({ from, to, order }) => {
    if (from === to) return [];
    const marriage = links.get(from)?.find(({ other, marriage }) => marriage && other === to);
    const points = marriage?.points ?? route(from, to, false) ?? route(from, to, true);
    if (!points) return [];
    const length = points.slice(1).reduce((sum, point, i) => sum + Math.hypot(point.x - points[i].x, point.y - points[i].y), 0);
    return [{ key: `${from}>${to}`, order, length: Math.ceil(length), points }];
  });
}

// The CLI's line starts lower case ("took nothing: ..."); on the page a line starts with a capital.
const sentence = (text: string) => text.charAt(0).toUpperCase() + text.slice(1);

const listed = new Intl.ListFormat('en-US');

/** Each child's recorded parents by name, as "J. J. Reed and Rachel Norman Reed", in the record's
 * order. The list on a phone has no lines between the cards, so each card says whose child it is. */
export function childOfLines({ people, child_of }: Pick<FamilyExport['facts'], 'people' | 'child_of'>): ReadonlyMap<string, string> {
  const names = new Map(people.map(({ id, name }) => [id, name]));
  const parents = new Map<string, string[]>();
  for (const { child, parent } of child_of) {
    const list = parents.get(child) ?? [];
    if (!list.includes(parent)) list.push(parent);
    parents.set(child, list);
  }
  return new Map([...parents].map(([child, ids]) => [child, listed.format(ids.map((id) => names.get(id) ?? id))]));
}

export function FamilyCards({ facts, asof, rows, patterns, selected, highlighted, replayHighlighted, passed, choose, newHeir, looped,
  stepDeaths = [], tookNothingMarks = new Map(), addHeir, whatIf }: {
  facts: FamilyExport['facts'];
  asof: string;
  rows: Holding[];
  patterns: ReadonlyMap<string, LandPattern>;
  selected?: string;
  newHeir?: string;
  highlighted: ReadonlySet<string>;
  replayHighlighted: ReadonlySet<string>;
  // The selected owner's PASSED_TO steps, drawn over the chart's lines from each death to its heir.
  passed?: readonly PassedStep[];
  // People on the loop a refused edit would close.
  looped?: ReadonlySet<string>;
  // Each death on the slider's step: what it wrote to the graph, the relatives who took no share at
  // it, and the cards to mark.
  stepDeaths?: readonly { person: string; name: string; rows: readonly LeftOut[];
    written?: { passed: number; sum: Share; lines: readonly string[] } }[];
  // Relatives who took nothing at the step's one death, with why, said in a few words on the card.
  tookNothingMarks?: ReadonlyMap<string, LeftOutReason>;
  choose?: (owner: string, button: HTMLButtonElement) => void;
  // The dead people whose card offers a late heir, and what pressing it does.
  addHeir?: { parents: ReadonlySet<string>; busy: boolean; add: (parent: string) => void };
  // The dead people whose card asks what the land would be had they not died, the one asked, and
  // what pressing it does.
  whatIf?: { people: ReadonlySet<string>; asked?: string; busy: boolean; ask: (person: string, button: HTMLButtonElement) => void };
}) {
  const container = useRef<HTMLDivElement>(null);
  const [desktop, setDesktop] = useState(false);
  const [panelWidth, setPanelWidth] = useState(0);
  const [expanded, setExpanded] = useState<ReadonlySet<number>>(() => new Set());
  const chart = useMemo(() => layoutFamily(facts), [facts]);
  const people = useMemo(() => new Map(facts.people.map((person) => [person.id, person])), [facts]);
  const parentsOf = useMemo(() => childOfLines(facts), [facts]);
  const lineId = useId();
  const passedKey = passed?.map(({ from, to, order }) => `${from}>${to}@${order}`).join(' ') ?? '';
  // passedKey stands for passed, which Land rebuilds on every render.
  const routes = useMemo(() => routeSteps(chart, passed ?? []), [chart, passedKey]);
  const shares = new Map(rows.map((holding) => [holding.owner, holding]));
  const folded = facts.people.length > 300;
  const diagram = desktop && !folded;
  const scale = chart.width > panelWidth ? Math.max(minChartScale, panelWidth / chart.width) : 1;
  // Each + and What if? box in the chart's own units, with a little room around it. The path's
  // band and its bold lines stop at these boxes and run on past them, so they never cross a
  // control's words; the chart's thin lines still show through the clear controls.
  const knockout = useId();
  const controls = diagram ? chart.generations.flat().flatMap(({ id, x, y }) => {
    const top = y + chart.cardHeight / 2 + controlGap / scale;
    const size = controlSize / scale;
    const pad = knockoutPad / scale;
    const boxes = [
      ...whatIf?.people.has(id) ? [{ key: `what-if ${id}`, x: x - chart.cardWidth / 2, width: whatIfWidth / scale }] : [],
      ...addHeir?.parents.has(id) ? [{ key: `add-heir ${id}`, x: x + chart.cardWidth / 2 - size, width: size }] : [],
    ];
    return boxes.map(({ key, x, width }) => ({ key, x: x - pad, y: top - pad, width: width + 2 * pad, height: size + 2 * pad }));
  }) : [];
  const knockoutMask = controls.length ? `url(#${knockout})` : undefined;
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
    {/* A + or a What if under a card in the last generation needs room below the chart. */}
    <div ref={container} class={diagram ? 'family-chart-scroll' : undefined}
      style={diagram && chart.generations.at(-1)?.some(({ id }) => addHeir?.parents.has(id) || whatIf?.people.has(id)) ? { paddingBlockEnd: '28px' } : undefined}>
      <div class={diagram ? 'family-chart' : 'family-list'}
        // The late-heir + divides its size by the zoom, so it stays a 24 px target in a zoomed-out chart.
        style={diagram ? { width: chart.width, height: chart.height, zoom: scale, '--chart-zoom': String(scale),
          '--what-if-width': `${whatIfWidth}px` } : undefined}>
        {diagram && <svg class="family-edges" viewBox={`0 0 ${chart.width} ${chart.height}`} aria-hidden="true">
          {/* Under the chart's own lines, so a dashed line stays dashed where a share passed along it. */}
          {routes.length > 0 && <g key={selected} class="family-passed" mask={knockoutMask}>
            {routes.map(({ key, order, length, points }) => <polyline key={key} data-passed={key}
              style={`--length: ${length}; --order: ${order}`} points={points.map(({ x, y }) => `${x},${y}`).join(' ')} />)}
          </g>}
          {chart.edges.map(({ from, to, kind, points }, i) => {
            const active = highlighted.has(to) && from.some((parent) => highlighted.has(parent))
              || replayHighlighted.has(to) && from.some((parent) => replayHighlighted.has(parent));
            const dash = kind === 'parent-only' ? 'line-parent-only' : undefined;
            const line = points.map(({ x, y }) => `${x},${y}`).join(' ');
            if (!active) return <polyline key={i} class={dash} points={line} />;
            // A bold line stops at each control; the thin line under it carries on through.
            return <Fragment key={i}>
              {knockoutMask && <polyline class={dash} points={line} />}
              <polyline class={[dash, 'line-active'].filter(Boolean).join(' ')} mask={knockoutMask} points={line} />
            </Fragment>;
          })}
          {knockoutMask && <defs>
            <mask id={knockout} class="family-knockout" maskUnits="userSpaceOnUse" x="0" y="0" width={chart.width} height={chart.height}>
              <rect x="0" y="0" width={chart.width} height={chart.height} fill="white" />
              {controls.map(({ key, x, y, width, height }) => <rect key={key} data-knockout={key}
                x={x} y={y} width={width} height={height} fill="black" />)}
            </mask>
          </defs>}
        </svg>}
        {chart.generations.map((generation, i) => {
          const label = `Generation ${i + 1}, ${generation.length} ${generation.length === 1 ? 'person' : 'people'}`;
          const open = expanded.has(i);
          const cards = (!folded || open) && <ul role="list" aria-label={label}>
              {generation.map(({ id, x, y }, j) => {
                const person = people.get(id)!;
                const holding = shares.get(id);
                // In the list, where no line joins the cards, whose child this is.
                const parentLine = diagram ? undefined : parentsOf.get(id);
                const described = parentLine ? `${lineId}-${i}-${j}` : undefined;
                const dead = !!person.died_to && person.died_to <= asof;
                const born = person.born_to && person.born_to <= asof ? person.born_to.slice(0, 4) : null;
                const years = [born && `b. ${born}`, dead && `d. ${person.died_to!.slice(0, 4)}`].filter(Boolean);
                return <li key={id} style={diagram
                  ? { left: x - chart.cardWidth / 2, top: y - chart.cardHeight / 2, width: chart.cardWidth, height: chart.cardHeight }
                  : undefined}>
                  <button type="button" disabled={!choose} aria-expanded={selected === id} data-line={highlighted.has(id) || undefined}
                    data-replay-line={replayHighlighted.has(id) || undefined}
                    data-dead={dead || undefined} data-new-heir={id === newHeir || undefined}
                    data-loop={looped?.has(id) || undefined} aria-describedby={described}
                    data-person={id} onClick={(event) => choose?.(id, event.currentTarget)}>
                    <span>{person.name}</span>
                    {years.length > 0 && <small>{years.join(' · ')}</small>}
                    {(holding || highlighted.has(id) || looped?.has(id) || tookNothingMarks.has(id)) && <div class="family-card-value">
                      {holding && <span class="family-share">
                        <span class="land-swatch" data-pattern={patterns.get(id)} aria-hidden="true" />
                        <strong>{`${holding.num}/${holding.den}`}</strong>
                      </span>}
                      {/* On the chosen owner's path: a share passed to them through this person. */}
                      {highlighted.has(id) && <small>On path</small>}
                      {looped?.has(id) && <small>Loop</small>}
                      {tookNothingMarks.has(id) && <small data-took-nothing-mark={tookNothingMarks.get(id)}>
                        {leftOutMark[tookNothingMarks.get(id)!]}</small>}
                    </div>}
                  </button>
                  {addHeir?.parents.has(id) && <button type="button" class="family-add-heir" data-add-heir={id}
                    aria-label={`Add a late heir to ${person.name}`} title="Add a late heir"
                    aria-disabled={addHeir.busy || undefined}
                    onClick={() => { if (!addHeir.busy) addHeir.add(id); }}>
                    <span aria-hidden="true">+</span>
                  </button>}
                  {whatIf?.people.has(id) && <button type="button" class="family-what-if" data-what-if={id}
                    aria-label={`What if ${person.name} hadn't died?`} aria-pressed={whatIf.asked === id}
                    aria-disabled={whatIf.busy || undefined}
                    onClick={(event) => { if (!whatIf.busy) whatIf.ask(id, event.currentTarget); }}>What if?</button>}
                  {/* Last in the item, so the card stays its first child, and shown above the card. */}
                  {parentLine && <p class="family-child-of" id={described} data-child-of={id}>Child of {parentLine}</p>}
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
    {stepDeaths.map(({ person, name, written, rows: left }) => <div class="family-step-death" key={person} data-step-death={person}>
      <p>At {name}'s death</p>
      {written && <>
        <p class="write-receipt-label" data-write-summary={person}>Written in this tab's replay: 1 SETTLED_UNDER,
          {' '}{written.passed} PASSED_TO. Shares add to {fraction(written.sum)}.</p>
        <details class="write-receipt-details">
          <summary>The writes</summary>
          <pre class="write-receipt" data-write-receipt={person}><code>{written.lines.join('\n')}</code></pre>
        </details>
      </>}
      {left.length > 0 && <ul role="list" data-took-nothing-at={person}>{left.map((row) =>
        <li key={row.person} data-took-nothing={row.person}>{sentence(leftOutLine(row))}</li>)}</ul>}
    </div>)}
    {diagram && chart.edges.some(({ kind }) => kind === 'parent-only') &&
      <p class="family-edge-key">Dashed line: the record names only this parent.</p>}
  </section>;
}

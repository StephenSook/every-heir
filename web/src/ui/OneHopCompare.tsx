import { useLayoutEffect, useRef } from 'preact/hooks';
import { everyHop, oneHop } from '../engine/hops';
import { gcd } from '../engine/rational';
import type { Holding } from '../engine/verify';
import { landPattern, layoutLandBar, orderLandRows } from './land-layout';
import './one-hop.css';

// Splits a quantified pattern at its quantifier, so the one token that differs can be marked.
function patternParts(pattern: string) {
  const at = pattern.lastIndexOf('{');
  return [pattern.slice(0, at), pattern.slice(at)] as const;
}

// The switch beside the land bar and, when it is on, what holdings.cypher finds at one hop: a
// ghost bar whose unfound part is left empty, above the real bar, which follows every death.
export function OneHopCompare({ on, toggle, rows, busy, owners, names, failed }: {
  on: boolean;
  toggle: () => void;
  rows?: Holding[];
  // The rows are the last read, for an earlier snapshot, while the one on screen is read.
  busy: boolean;
  // The owners on the snapshot the rows were read for.
  owners: number;
  names: ReadonlyMap<string, string>;
  failed: boolean;
}) {
  const strip = useRef<HTMLDivElement>(null);
  const ordered = rows && orderLandRows(rows);
  const layout = ordered && layoutLandBar(ordered, 0);
  const columns = layout?.segments.map(({ weight }) => `minmax(0, ${weight}fr)`).join(' ') ?? '';
  useLayoutEffect(() => { if (strip.current) strip.current.style.gridTemplateColumns = columns; }, [columns]);
  const missing = layout?.segments.find((segment) => segment.kind === 'unrecorded');
  const missingText = layout && missing ? (() => {
    const k = gcd(missing.weight, layout.denominator);
    return `${missing.weight / k}/${layout.denominator / k}`;
  })() : undefined;
  const [onePrefix, oneToken] = patternParts(oneHop);
  const [everyPrefix, everyToken] = patternParts(everyHop);

  return <div class="one-hop">
    <button type="button" class="one-hop-switch" aria-pressed={on} onClick={toggle}>One hop only</button>
    {on && failed && <p role="alert">The one-hop query did not run.</p>}
    {on && rows && layout && <section aria-label="One hop against every hop" aria-busy={busy}>
      <p class="one-hop-count" role="status">{rows.length !== owners
        ? `One hop finds ${rows.length} of ${owners} owners.`
        : owners === 1 ? 'One hop finds the one owner.' : `One hop finds all ${owners} owners.`}</p>
      <div ref={strip} class="one-hop-strip" aria-hidden="true">
        {layout.segments.map((segment, index) => <span key={segment.kind === 'owner' ? segment.row.owner : segment.kind}
          data-segment={segment.kind} data-pattern={landPattern(segment, index)} />)}
      </div>
      <ul class="one-hop-rows" role="list">
        {layout.segments.flatMap((segment, index) => segment.kind === 'owner'
          ? [<li key={segment.row.owner} data-one-hop-owner={segment.row.owner}>
            <span class="land-swatch" data-pattern={landPattern(segment, index)} aria-hidden="true" />
            {names.get(segment.row.owner) ?? segment.row.owner} <strong>{segment.row.num.toString()}/{segment.row.den.toString()}</strong>
          </li>]
          : segment.kind === 'tail' ? segment.members.map(({ row }) => <li key={row.owner} data-one-hop-owner={row.owner}>
            <span class="land-swatch" data-pattern="tail" aria-hidden="true" />
            {names.get(row.owner) ?? row.owner} <strong>{row.num.toString()}/{row.den.toString()}</strong>
          </li>) : [])}
        {missingText && <li data-one-hop-missing>
          <span class="land-swatch" data-pattern="unrecorded" aria-hidden="true" />Not found <strong>{missingText}</strong>
        </li>}
      </ul>
      <dl class="one-hop-patterns">
        <dt><code>{onePrefix}<mark>{oneToken}</mark></code></dt><dd>One hop, above</dd>
        <dt><code>{everyPrefix}<mark>{everyToken}</mark></code></dt><dd>Every hop, the bar below</dd>
      </dl>
    </section>}
  </div>;
}

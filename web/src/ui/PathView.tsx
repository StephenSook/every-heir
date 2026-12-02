import { useLayoutEffect, useRef } from 'preact/hooks';
import holdingsCypher from '../../../cypher/holdings.cypher?raw';
import { childLineAssumptions } from '../engine/child-eligibility';
import type { FamilyExport } from '../engine/export-types';
import { holdingsParameters } from '../engine/holdings-parameters';
import type { Snapshot } from '../engine/protocol';
import type { Share } from '../engine/rational';
import { RuleBesideShare } from './RuleBesideShare';

function fraction({ num, den }: Share) {
  return `${num}/${den}`;
}

export function PathView({ owner, snapshot, version, tracts, names, close, childLinks }: {
  owner: string;
  snapshot: Snapshot;
  version: string;
  tracts: FamilyExport['facts']['tracts'];
  names: ReadonlyMap<string, string>;
  close: () => void;
  childLinks?: FamilyExport['facts']['child_of'];
}) {
  const { asof, rows, paths, queryMs } = snapshot;
  const name = names.get(owner) ?? owner;
  const dialog = useRef<HTMLDialogElement>(null);
  const title = useRef<HTMLHeadingElement>(null);
  const holdings = rows.filter((row) => row.owner === owner);

  useLayoutEffect(() => {
    const panel = dialog.current!;
    const phone = matchMedia('(max-width: 899px)');
    function sync() {
      if (panel.open) panel.close();
      if (phone.matches) panel.showModal();
      else {
        panel.open = true;
        panel.scrollIntoView({ block: 'start' });
      }
      title.current?.focus({ preventScroll: true });
    }
    sync();
    phone.addEventListener('change', sync);
    return () => {
      phone.removeEventListener('change', sync);
      panel.close();
    };
  }, []);

  return <dialog class="path-view" data-share-path="" aria-label={name} ref={dialog}
    onCancel={(event) => { event.preventDefault(); close(); }}>
    <header class="path-header">
      <h2 class="panel-heading" tabIndex={-1} ref={title}>{name}</h2>
      <button type="button" onClick={close} aria-label="Close path">Close</button>
    </header>
    {holdings.length === 0 && <p>No recorded share on this date.</p>}
    {holdings.map((holding) => {
      const lines = paths.find(({ owner, tract }) => owner === holding.owner && tract === holding.tract)!.lines;
      const total = fraction(holding);
      return <div class="path-holding" key={holding.tract}>
        <p class="path-result"><strong>{total}</strong> <span>{lines.length} {lines.length === 1 ? 'line' : 'lines'}</span></p>
        {lines.map(({ start, initial, steps, product }, i) => <section class="path-line" key={i}>
          <h3>Line {i + 1}</h3>
          <p class="path-origin">{names.get(start) ?? start} <strong>{fraction(initial)}</strong></p>
          {steps.length === 0 ? <p class="path-original">{childLinks ? 'Original holding entered for this family.' : 'Original holding from the court record.'}</p>
            : <ol role="list" aria-label={`Line ${i + 1} transfers`}>
              {steps.map(({ from, to, share, statute }) => <li key={to} data-path-step data-from={from} data-to={to}>
                <p class="path-step">{names.get(to) ?? to} <strong>{fraction(share)}</strong></p>
                <RuleBesideShare statute={statute} />
                {childLinks && childLineAssumptions(from, to, childLinks, names).map((line) => <p key={line}>{line}</p>)}
              </li>)}
            </ol>}
          <p class="path-product">Line share <strong data-line-product>{fraction(product)}</strong></p>
        </section>)}
        {lines.length > 1 && <p class="path-sum" data-path-sum>{lines.map(({ product }) => fraction(product)).join(' + ')} = {total}</p>}
      </div>;
    })}
    <details class="record-disclosure path-query" key={asof}>
      <summary>How the graph worked this out</summary>
      <p>Relate {version} ran this query in this tab: {rows.length} rows in {queryMs.toFixed(1)} ms</p>
      <p>Owner in the result: {owner}</p>
      {tracts.map(({ id }) => <pre class="exact-output" key={id}><code data-holdings-params>
        {JSON.stringify(holdingsParameters(id, asof), null, 2)}
      </code></pre>)}
      <pre class="exact-output"><code data-holdings-query>{holdingsCypher}</code></pre>
    </details>
  </dialog>;
}

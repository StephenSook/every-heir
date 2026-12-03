import { useId, useState } from 'preact/hooks';
import writeShares from '../../../cypher/write_shares.cypher?raw';
import type { PathLine } from '../engine/paths';

export function RuleBesideShare({ steps }: { steps: PathLine['steps'] }) {
  const details = useId();
  const [open, setOpen] = useState(false);

  return <div class="path-line-query">
    <button type="button" aria-expanded={open} aria-controls={details} onClick={() => setOpen(!open)}>
      {open ? 'Hide query' : 'Show query'}
    </button>
    <div id={details} hidden={!open}>
      {steps.length === 0 ? <p>No transfer on this line.</p> : <>
        <dl>
          {steps.map(({ to, statute }) => <div key={to}>
            <dt>Rule</dt><dd>{statute.rule}</dd>
            <dt>Source hash</dt><dd>{statute.sha256.slice(0, 12)}</dd>
          </div>)}
          <div><dt>Cypher</dt><dd>write_shares.cypher</dd></div>
        </dl>
        <pre><code>{writeShares.trim()}</code></pre>
      </>}
    </div>
  </div>;
}

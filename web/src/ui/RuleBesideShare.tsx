import { useId, useState } from 'preact/hooks';
import writeShares from '../../../cypher/write_shares.cypher?raw';
import type { Statute } from '../engine/paths';

export function RuleBesideShare({ statute }: { statute: Statute }) {
  const details = useId();
  const [open, setOpen] = useState(false);

  return <div class="path-rule">
    <a href={statute.url} target="_blank" rel="noreferrer">{statute.cite}</a>
    <blockquote cite={statute.url} data-quote-key={statute.key}>{statute.text}</blockquote>
    <button type="button" aria-expanded={open} aria-controls={details} onClick={() => setOpen(!open)}>
      {open ? 'Hide query' : 'Show query'}
    </button>
    <div id={details} hidden={!open}>
      <dl>
        <dt>Rule</dt><dd>{statute.rule}</dd>
        <dt>Source hash</dt><dd>{statute.sha256.slice(0, 12)}</dd>
        <dt>Cypher</dt><dd>write_shares.cypher</dd>
      </dl>
      <pre><code>{writeShares.trim()}</code></pre>
    </div>
  </div>;
}

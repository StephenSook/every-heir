import { useId, useState } from 'preact/hooks';
import holdingsCypher from '../../../cypher/holdings.cypher?raw';
import writeShares from '../../../cypher/write_shares.cypher?raw';
import type { PathLine } from '../engine/paths';

// A line of descent shows both sides of the graph. The write is write_shares.cypher, which stored
// each PASSED_TO share on the line. The read is holdings.cypher, the statement the worker runs for
// the date on screen (engine/queries.ts loads the same file), which multiplies the shares along
// each line and adds the lines that end at one owner.
export function RuleBesideShare({ steps }: { steps: PathLine['steps'] }) {
  const writeId = useId();
  const readId = useId();
  const [writeOpen, setWriteOpen] = useState(false);
  const [readOpen, setReadOpen] = useState(false);

  return <div class="path-line-query">
    <div class="path-line-query-actions">
      <button type="button" aria-expanded={writeOpen} aria-controls={writeId} onClick={() => setWriteOpen(!writeOpen)}>
        {writeOpen ? 'Hide the write' : 'Show the write'}
      </button>
      <button type="button" aria-expanded={readOpen} aria-controls={readId} onClick={() => setReadOpen(!readOpen)}>
        {readOpen ? 'Hide the read' : 'Show the read'}
      </button>
    </div>
    <div id={writeId} hidden={!writeOpen}>
      {steps.length === 0 ? <p>No transfer on this line.</p> : <>
        <dl>
          {steps.map(({ to, statute }) => <div key={to}>
            <dt>Rule</dt><dd>{statute.rule}</dd>
            <dt>Source hash</dt><dd>{statute.sha256.slice(0, 12)}</dd>
          </div>)}
          <div><dt>Cypher</dt><dd>write_shares.cypher</dd></div>
        </dl>
        <pre><code data-write-shares>{writeShares.trim()}</code></pre>
      </>}
    </div>
    <div id={readId} hidden={!readOpen}>
      <p>Relate runs this read for the date on screen. It multiplies the shares along each line and adds the lines
        that end at one owner.</p>
      <dl>
        <div><dt>Cypher</dt><dd>holdings.cypher</dd></div>
      </dl>
      <pre><code data-holdings-read>{holdingsCypher}</code></pre>
    </div>
  </div>;
}

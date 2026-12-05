import { useState } from 'preact/hooks';
import type { LawMatch, WorkerRequest, WorkerResponse } from '../engine/protocol';
import { lawYears } from './law-years';
import { StatuteQuote } from './StatuteQuote';
import './law-search.css';

type Found = { sent: string | null; found: LawMatch[] };

function statusLine({ sent, found }: Found) {
  if (sent === null) return 'Type a word of two or more letters.';
  if (!found.length) return `No match for ${sent}.`;
  return `${found.length} ${found.length === 1 ? 'match' : 'matches'} for ${sent}.`;
}

// Search the law by its own words: the statute and court quotes in the rule book, found with the
// rules store's full-text index (cypher/search_quotes.cypher). Each match shows its statute line,
// its source and the deaths its rule covers; a rule the engine never settles under says why.
export function LawSearch({ send }: { send: (request: WorkerRequest) => Promise<WorkerResponse> }) {
  const [pending, setPending] = useState(false);
  const [result, setResult] = useState<Found | 'failed'>();
  const today = new Date().toISOString().slice(0, 10);

  async function submit(event: SubmitEvent & { currentTarget: HTMLFormElement }) {
    event.preventDefault();
    if (pending) return;
    const text = String(new FormData(event.currentTarget).get('words') ?? '');
    setPending(true);
    try {
      const reply = await send({ kind: 'search_law', text });
      setResult(reply.kind === 'law_found' && reply.text === text ? { sent: reply.sent, found: reply.found } : 'failed');
    } catch {
      setResult('failed');
    } finally {
      setPending(false);
    }
  }

  const found = result && result !== 'failed' ? result : undefined;
  return <section class="law-search" aria-labelledby="law-search-heading">
    <h2 id="law-search-heading">Search the law</h2>
    <form role="search" aria-labelledby="law-search-heading" autoComplete="off" onSubmit={submit}>
      <label>Words <input type="search" name="words" enterKeyHint="search" /></label>
      <button type="submit" aria-disabled={pending}>{pending ? 'Searching' : 'Search'}</button>
    </form>
    {/* Always in the page, so its first answer is read out too. */}
    <p class="law-status" role="status">{found ? statusLine(found) : ''}</p>
    {result === 'failed' && <p role="alert">The search did not run.</p>}
    {found && found.found.length > 0 && <ol class="law-matches">
      {found.found.map(({ statute, from, to, unused }) => <li key={statute.key} data-law-match={statute.key}>
        <p class="law-covers">For deaths {lawYears(from, to, today).replace(/^Before/, 'before')}
          {unused && <>. Not used to settle: <code>{unused}</code></>}</p>
        {/* The path view's rule box: its links and buttons are full targets and its quote clamps. */}
        <div class="path-rule"><StatuteQuote statute={statute} newTab clamp fetchSourcePages /></div>
      </li>)}
    </ol>}
  </section>;
}

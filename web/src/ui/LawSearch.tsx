import { useState } from 'preact/hooks';
import type { LawMatch, LawShare, LawTract, LawWalk, WorkerRequest, WorkerResponse } from '../engine/protocol';
import { lawCovers } from './law-years';
import { StatuteQuote } from './StatuteQuote';
import './law-search.css';

// family: the family the walk read, as the worker held it when the search ran.
type Found = { sent: string | null; found: LawMatch[]; family?: string };

function statusLine({ sent, found }: Found) {
  if (sent === null) return 'Type a word of two or more letters.';
  if (!found.length) return `No match for ${sent}.`;
  return `${found.length} ${found.length === 1 ? 'match' : 'matches'} for ${sent}.`;
}

const fraction = ({ num, den }: { num: string; den: string }) => `${num}/${den}`;

// Each death's shares that cite the line, in a sentence: one heir by name, more by count.
function gave(shares: LawShare[]) {
  const deaths = [...new Map(shares.map(({ decedent, decedent_name }) => [decedent, decedent_name])).entries()];
  return deaths.map(([id, name]) => {
    const given = shares.filter(({ decedent }) => decedent === id);
    return given.length === 1
      ? `${name}'s death gave ${given[0].heir_name} ${fraction(given[0])} by this line.`
      : `${name}'s death gave ${given.length} heirs shares by this line.`;
  }).join(' ');
}

// Who holds one tract through the line today, from the family record (no sale, gift or deed is
// read), and how many of them died with the estate not worked out. With one tract the tract goes
// unnamed; parts of different tracts are never added together.
function held({ name, owners, total, unsettled }: LawTract, named: boolean) {
  const where = named ? ` on ${name},` : '';
  const who = `${owners} ${owners === 1 ? 'owner holds' : 'owners hold'}`;
  const open = unsettled === 0 ? ''
    : owners === 1 ? ' That owner died with the estate not worked out.'
    : ` ${unsettled} of them died with the estate not worked out.`;
  return `Today${where} ${who} ${fraction(total)} through it, by the family record.${open}`;
}

// The family half of a match: the shares that cite the line and today's owners whose land came
// down through them. A line no share in this family cites shows nothing more.
function Walk({ walk, family }: { walk: LawWalk; family: string }) {
  if (!walk.shares.length) return null;
  const named = walk.tracts.length > 1;
  const tractName = new Map(walk.tracts.map(({ tract, name }) => [tract, name]));
  return <div class="law-walk">
    <p>In {family}: {gave(walk.shares)}</p>
    {walk.unclear.length > 0
      ? <p>Today no owner can be named: {walk.unclear.map(({ name }) => name).join(', ')} died in a date range that includes today.</p>
      : walk.tracts.map((tract) => <p key={tract.tract}>{held(tract, named)}</p>)}
    <details>
      <summary>Shares and owners</summary>
      <p class="law-walk-label">Each share of an estate</p>
      <ul class="law-walk-shares">{walk.shares.map((share) => <li key={`${share.decedent}/${share.heir}`}>
        {share.decedent_name} to {share.heir_name}: {fraction(share)}</li>)}</ul>
      {walk.owners.length > 0 && <>
        <p class="law-walk-label">Each owner's part of the land through this line</p>
        <ul class="law-walk-owners">{walk.owners.map((owner) => <li key={`${owner.tract}/${owner.owner}`}>
          {owner.name}: {fraction(owner)}{named && ` of ${tractName.get(owner.tract)}`}
          {owner.died_unsettled && <> <span class="what-if-tag">Estate not worked out</span></>}</li>)}</ul>
      </>}
    </details>
  </div>;
}

// Search the law by its own words: the statute and court quotes in the rule book, found with the
// rules store's full-text index (cypher/search_quotes.cypher). Each match shows its statute line,
// its source and the deaths its rule covers; a rule the engine never settles under says why. Then
// each line walks into the family the page holds, on today's date: the shares that cite it and
// the owners who hold land through them (cypher/questions/law_shares.cypher). The box opens with
// "wife", which finds a line Reed v. Norman's shares rest on.
export function LawSearch({ send }: { send: (request: WorkerRequest) => Promise<WorkerResponse> }) {
  const [pending, setPending] = useState(false);
  const [result, setResult] = useState<Found | 'failed'>();

  async function submit(event: SubmitEvent & { currentTarget: HTMLFormElement }) {
    event.preventDefault();
    if (pending) return;
    const text = String(new FormData(event.currentTarget).get('words') ?? '');
    // Today's date as the press reads it, so a page left open past midnight asks for the new day.
    const today = new Date().toLocaleDateString('sv-SE');
    setPending(true);
    try {
      const reply = await send({ kind: 'search_law', text, asof: today });
      // The label is the family the worker walked, edited or not, never the one on screen at the press.
      const family = reply.kind === 'law_found' && reply.family
        ? `${reply.family.title}${reply.family.edited ? ' · Edited family' : ''}` : undefined;
      setResult(reply.kind === 'law_found' && reply.text === text ? { sent: reply.sent, found: reply.found, family } : 'failed');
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
      <label>Words <input type="search" name="words" enterKeyHint="search" defaultValue="wife" /></label>
      <button type="submit" aria-disabled={pending}>{pending ? 'Searching' : 'Search'}</button>
    </form>
    {/* Always in the page, so its first answer is read out too. */}
    <p class="law-status" role="status">{found ? statusLine(found) : ''}</p>
    {result === 'failed' && <p role="alert">The search did not run.</p>}
    {found && found.found.length > 0 && <ol class="law-matches">
      {found.found.map(({ statute, from, to, unused, walk }) => <li key={statute.key} data-law-match={statute.key}>
        <p class="law-covers">{lawCovers(from, to)}
          {unused && <>. Not used to settle: <code>{unused}</code></>}</p>
        {/* The path view's rule box: its links and buttons are full targets and its quote clamps. */}
        <div class="path-rule"><StatuteQuote statute={statute} newTab clamp fetchSourcePages /></div>
        {walk && found.family && <Walk walk={walk} family={found.family} />}
      </li>)}
    </ol>}
  </section>;
}

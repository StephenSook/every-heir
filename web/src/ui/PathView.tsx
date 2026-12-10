import { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'preact/hooks';
import { holdingsCommand } from 'virtual:readme-facts';
import holdingsCypher from '../../../cypher/holdings.cypher?raw';
import { childLineAssumptions } from '../engine/child-eligibility';
import type { FamilyExport, Person } from '../engine/export-types';
import { holdingsParameters } from '../engine/holdings-parameters';
import { liveRelateVersion } from '../engine/live-version';
import type { HoodRead, Snapshot } from '../engine/protocol';
import { reedFamilyId } from '../engine/verify';
import { ActionBlock } from './ActionBlock';
import { shareLimit } from './limits';
import { createHoldingsCommandFormatter } from './holdings-command';
import { PathPlayback } from './PathPlayback';
import { playbackFrames, playbackPlan } from './path-playback';
import { formatPathLine, fraction, opinionSentences, pathDeathText, readReceipt } from './path-text';
import { holdingsMatchExcerpt } from './query-excerpt';
import { RuleBesideShare } from './RuleBesideShare';
import { ShareDiamond } from './ShareDiamond';
import { StatuteQuote } from './StatuteQuote';

const holdingsMatch = holdingsMatchExcerpt(holdingsCypher);
const formatHoldingsCommand = createHoldingsCommandFormatter(holdingsCommand);

function HoldingsCommand({ command }: { command: string }) {
  const [message, setMessage] = useState('Copy');
  return <>
    <pre class="exact-output"><code data-holdings-command="">{command}</code></pre>
    <ActionBlock onClick={async () => {
      try {
        await navigator.clipboard.writeText(command);
        setMessage('Copied');
      } catch {
        setMessage('Copy failed');
      }
    }}>{message}</ActionBlock>
  </>;
}

export function PathView({ owner, snapshot, tracts, names, person, close, childLinks, courtFamilyId, askHref, readPlan }: {
  owner: string;
  snapshot: Snapshot;
  tracts: FamilyExport['facts']['tracts'];
  names: ReadonlyMap<string, string>;
  person?: Person;
  close: () => void;
  childLinks?: FamilyExport['facts']['child_of'];
  courtFamilyId?: string;
  // Ask the graph on the judge page, where the same query runs for the same date. None for a family
  // typed in, which Ask doesn't read.
  askHref?: string;
  // The worker's PROFILE plans of the holdings query on a date, which the playback lights row by row.
  readPlan?: (asof: string) => Promise<HoodRead | undefined>;
}) {
  const { asof, rows, paths, queryMs } = snapshot;
  const version = liveRelateVersion.value;
  const name = names.get(owner) ?? owner;
  const sentences = courtFamilyId === reedFamilyId && person ? opinionSentences(person) : [];
  const dialog = useRef<HTMLDialogElement>(null);
  const title = useRef<HTMLHeadingElement>(null);
  const [openDate, setOpenDate] = useState<string>();
  const showPlayback = openDate === asof;
  // Read each time the playback opens, and kept only for that opening and the snapshot it was read
  // for, so a plan never lights rows of an older graph, date or opening while a new read is pending.
  // The reader is a ref, so a new callback doesn't read again.
  const reader = useRef(readPlan);
  reader.current = readPlan;
  const [opening, setOpening] = useState(0);
  const [planRead, setPlanRead] = useState<{ opening: number; snapshot: Snapshot; read?: HoodRead }>();
  useEffect(() => {
    if (!showPlayback || !reader.current) return;
    let live = true;
    const done = (read?: HoodRead) => { if (live) setPlanRead({ opening, snapshot, read }); };
    void reader.current(snapshot.asof).then(done, () => done());
    return () => { live = false; };
  }, [showPlayback, snapshot, opening]);
  const plans = planRead?.opening === opening && planRead.snapshot === snapshot ? planRead.read?.plans : undefined;
  const holdings = useMemo(() => rows.filter((row) => row.owner === owner).map((holding) => {
    const lines = paths.find(({ owner, tract }) => owner === holding.owner && tract === holding.tract)?.lines ?? [];
    const tract = tracts.find(({ id }) => id === holding.tract)?.name ?? holding.tract;
    const frames = showPlayback ? playbackFrames(holding, lines, names) : [];
    const found = plans?.find((entry) => entry.tract === holding.tract);
    const plan = found?.plan.root ? playbackPlan(found.plan.root, found.elapsedMs) : undefined;
    return { holding, tract, lines, frames, plan };
  }), [rows, owner, paths, tracts, showPlayback, names, plans]);
  // One path in the graph's own notation: the tract, its first holder, and each PASSED_TO share.
  const chain = (tract: string, { start, initial, steps }: Snapshot['paths'][number]['lines'][number]) => {
    const tractName = tracts.find(({ id }) => id === tract)?.name ?? tract;
    const origin = `(${tractName})<-[:HELD ${fraction(initial)}]-(${names.get(start) ?? start})`;
    const transfers = steps.map(({ to, share }) => `-[:PASSED_TO ${fraction(share)}]->(${names.get(to) ?? to})`);
    return [origin, ...transfers].join('');
  };
  const chains = paths.filter((path) => path.owner === owner)
    .flatMap(({ tract, lines }) => lines.map((line) => chain(tract, line)));

  useLayoutEffect(() => { setOpenDate(undefined); }, [asof]);

  useLayoutEffect(() => {
    const panel = dialog.current!;
    const phone = matchMedia('(max-width: 899px)');
    function sync() {
      if (panel.open) panel.close();
      if (phone.matches) panel.showModal();
      else panel.open = true;
      title.current?.focus({ preventScroll: true });
    }
    sync();
    phone.addEventListener('change', sync);
    return () => {
      phone.removeEventListener('change', sync);
      panel.close();
    };
  }, []);

  // The query, its parameters and every path in the graph's notation. It sits right under the
  // first share's sum, the line it explains; keyed by date, so a new date opens it closed.
  const howItWorked = <details class="record-disclosure path-query" key={asof}
    onToggle={(event) => {
      const { open } = event.currentTarget;
      if (open) setOpening((count) => count + 1);
      setOpenDate(open ? asof : undefined);
    }}>
    <summary>How the graph worked this out</summary>
    {showPlayback && holdings.map(({ holding, tract, lines, frames, plan }) => frames.length > 0
      && <PathPlayback key={holding.tract} holding={holding} tract={tract} lines={lines} names={names} frames={frames}
        plan={plan} />)}
    <pre class="exact-output"><code data-holdings-match="">{holdingsMatch}</code></pre>
    {askHref && <p><a class="text-target" href={askHref}>Run it in Ask the graph</a></p>}
    {chains.length > 0 && <pre class="exact-output"><code data-holdings-chains="">{chains.join('\n')}</code></pre>}
    {courtFamilyId === reedFamilyId && <>
      <p>Run the same query yourself</p>
      {tracts.map(({ id }) => <HoldingsCommand key={id} command={formatHoldingsCommand(id, asof)} />)}
    </>}
    {version && <p>{readReceipt(version, rows.length, queryMs)}</p>}
    <p>Owner in the result: {owner}</p>
    {tracts.map(({ id }) => <pre class="exact-output" key={id}><code data-holdings-params>
      {JSON.stringify(holdingsParameters(id, asof), null, 2)}
    </code></pre>)}
    <details class="record-disclosure">
      <summary>Full query</summary>
      <pre class="exact-output"><code data-holdings-query>{holdingsCypher}</code></pre>
    </details>
  </details>;

  return <dialog class="path-view" data-share-path="" aria-label={name} ref={dialog}
    onCancel={(event) => { event.preventDefault(); close(); }}>
    <header class="path-header">
      <h2 class="panel-heading" tabIndex={-1} ref={title}>{name}</h2>
      <button type="button" onClick={close} aria-label="Close path">Close</button>
    </header>
    <p class="record-limit" data-share-limit>{shareLimit}</p>
    {holdings.length === 0 && <>
      <p>No recorded share on this date.</p>
      {howItWorked}
    </>}
    {holdings.map(({ holding, tract, lines, frames }, index) => {
      const total = fraction(holding);
      return <div class="path-holding" key={holding.tract}>
        <p class="path-result"><strong>{total}</strong> <span>{lines.length} {lines.length === 1 ? 'line' : 'lines'}</span></p>
        {lines.length > 1 && <p class="path-sum" data-path-sum>{lines.map(({ product }) => fraction(product)).join(' + ')} = {total}</p>}
        {index === 0 && howItWorked}
        {frames.length === 0 && lines.some(({ steps }) => steps.length > 0)
          && <ShareDiamond owner={holding.owner} total={holding} lines={lines} names={names} tract={tract} />}
        {lines.map((line, i) => {
          const { start, initial, steps } = line;
          const { transfers, factors, product } = formatPathLine(line, names);
          return <section class="path-line" key={i}>
            <h3>Line {i + 1}</h3>
            <p class="path-chain"><code data-path-chain="">{chain(holding.tract, line)}</code></p>
            <p class="path-origin">{names.get(start) ?? start} <strong>{fraction(initial)}</strong></p>
            {steps.length === 0 ? <p class="path-original">{childLinks ? 'Original holding entered for this family.' : 'Original holding from the court record.'}</p>
              : <ol role="list" aria-label={`Line ${i + 1} transfers`}>
                {steps.map((step, index) => {
                  const { from, to, statute } = step;
                  return <li key={to} data-path-step data-from={from} data-to={to}>
                    <p class="path-step">{names.get(to) ?? to}</p>
                    <p class="path-arithmetic">{transfers[index]}</p>
                    <p>{pathDeathText(step, names)}</p>
                    <div class="path-rule">
                      <StatuteQuote statute={statute} newTab clamp fetchSourcePages={courtFamilyId !== undefined} />
                    </div>
                    {childLinks && childLineAssumptions(from, to, childLinks, names).map((line) => <p key={line}>{line}</p>)}
                  </li>;
                })}
              </ol>}
            <p class="path-product">{factors} = <strong data-line-product>{product}</strong></p>
            <RuleBesideShare steps={steps} />
          </section>;
        })}
      </div>;
    })}
    {/* A plain block, not a labelled region: a labelled region that appears after load crashed
        axe in Playwright's Firefox (see UnderTheHood). Reed only: the later court families may
        name people who are alive. */}
    {sentences.length > 0 && <div class="path-opinion" data-path-opinion>
      <h3>From the opinion</h3>
      {/* Verbatim from the scan, so its errors stay ("J. 0. Reed"), as the statute quotes keep theirs. */}
      <p class="record-label" data-opinion-scan>Quoted as scanned, with the scan's own errors.</p>
      {sentences.map((sentence) => <blockquote key={sentence}>{sentence}</blockquote>)}
      {person?.cite && <p class="record-label"><cite>{person.cite}</cite></p>}
    </div>}
  </dialog>;
}

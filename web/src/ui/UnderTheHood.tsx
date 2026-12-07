import { Fragment } from 'preact';
import { useEffect, useLayoutEffect, useRef, useState } from 'preact/hooks';
import holdingsCypher from '../../../cypher/holdings.cypher?raw';
import { dependencies } from '../../package.json';
import type { FamilyExport } from '../engine/export-types';
import { planTable } from '../engine/plan-table';
import type { HoodRead, Snapshot, WorkerRequest, WorkerResponse } from '../engine/protocol';
import store from '../evidence/store.json';

const repoFiles = 'https://github.com/StephenSook/every-heir/blob/main/';
const packagePath = 'web/package.json';
const wasmPackage = '@relate/relate-wasm';
const holdingsPath = 'cypher/holdings.cypher';

const rows = [
  ['Embedded WASM', 'Relate replays the family in a worker in this tab.', packagePath],
  ['Shared cypher/ files', 'The web worker and the CLI use the same holdings query.', holdingsPath],
  [`Ontology: ${store.constraints} constraints`, 'The count comes from the committed store.', 'cypher/store_constraints.cypher'],
  ['Sealed court check', 'The sealed record holds the engine answers from before the court answer file was added.', 'results/held-out-sealed.json'],
] as const;

// A file path may break after a slash and nowhere else it can avoid, so a phone never shows a
// lone last letter on its own line.
function pathText(path: string) {
  return path.split('/').map((part, index, parts) => <Fragment key={index}>{part}{index < parts.length - 1 && <>/<wbr /></>}</Fragment>);
}

export type HoodSource = {
  facts: FamilyExport['facts'];
  snapshot: Snapshot;
  send: (request: WorkerRequest) => Promise<WorkerResponse>;
  privateFamily: boolean;
};

function split(total: number, ruleBook: number) {
  return `${total - ruleBook} family, ${ruleBook} rule book`;
}

function readPlan(...[root, elapsedMs]: Parameters<typeof planTable>) {
  try {
    return planTable(root, elapsedMs).join('\n');
  } catch {
    return '';
  }
}

export function UnderTheHood({ reveal = false, live }: { reveal?: boolean; live?: HoodSource }) {
  const band = useRef<HTMLDetailsElement>(null);
  const [open, setOpen] = useState(false);
  const [planOpen, setPlanOpen] = useState(true);
  const [read, setRead] = useState<{ facts: HoodSource['facts']; result?: HoodRead }>();
  const { facts, snapshot, send, privateFamily = false } = live ?? {};
  const asof = snapshot?.asof;
  const date = useRef(asof);
  useLayoutEffect(() => { date.current = asof; }, [asof]);

  useEffect(() => {
    if (!open || !send || !facts || !date.current) return;
    let active = true;
    const finish = (result?: HoodRead) => { if (active) setRead({ facts, result }); };
    void send({ kind: 'hood', asof: date.current, privateFamily }).then(
      (reply) => finish(reply.kind === 'hood' ? reply : undefined),
      () => finish(),
    );
    return () => { active = false; };
  }, [open, send, facts, privateFamily]);

  useLayoutEffect(() => {
    if (!reveal) return;
    const details = band.current!;
    details.open = true;
    details.querySelector('summary')?.focus({ preventScroll: true });
    details.scrollIntoView({ block: 'start' });
  }, [reveal]);

  const current = read?.facts === facts ? read : undefined;
  const result = current?.result;
  const plans = result?.plans.flatMap(({ tract, plan, rows, elapsedMs }) => {
    const text = plan.root ? readPlan(plan.root, elapsedMs) : '';
    return text ? [{ tract, text, rows }] : [];
  });
  return <section class="hood" aria-label="Under the hood">
    <details ref={band} onToggle={(event) => {
      if (event.target !== event.currentTarget) return;
      setOpen(event.currentTarget.open);
      if (!event.currentTarget.open) setRead(undefined);
    }}>
      <summary>Under the hood</summary>
      <div class="hood-rows">
        {/* A heading names this section, not aria-labelledby: the axe check crashed Playwright's
            Firefox on the labelled version (a test-tool crash, not one users meet). */}
        {snapshot && open && <section class="hood-live">
          <h2>Live in this tab</h2>
          {/* First and open by default, because the query plan is what judges come here to see. */}
          {result && !!plans?.length && <details open={planOpen} onToggle={(event) => setPlanOpen(event.currentTarget.open)}>
            <summary>Query plan from Relate</summary>
            {plans.map(({ tract, text, rows }) => <div key={tract}>
              <p>PROFILE of the bundled holdings query for {tract} on {result.asof} (all owners): {rows} {rows === 1 ? 'row' : 'rows'}</p>
              <pre tabIndex={0}>{text}</pre>
            </div>)}
            <p>Times change from run to run.</p>
          </details>}
          {!result && <p>{current ? 'Could not read the graph.' : 'Reading the graph.'}</p>}
          {result && <dl>
            <dt>Nodes</dt>
            <dd data-hood-count="nodes">{result.nodes}</dd>
            <dd class="hood-split" data-hood-split="nodes">{split(result.nodes, result.ruleBook.nodes)}</dd>
            <dt>Relationships</dt>
            <dd data-hood-count="relationships">{result.relationships}</dd>
            <dd class="hood-split" data-hood-split="relationships">{split(result.relationships, result.ruleBook.relationships)}</dd>
            {/* The constraints come from the rules store the graph is built on, and the timer
                covers the worker's whole read for the date, not the one holdings query. */}
            <dt>Rules store constraints</dt>
            <dd data-hood-count="constraints">{result.constraints}</dd>
            <dt>Last read of holdings, unclear dates and paths</dt>
            <dd data-hood-query-ms>{snapshot.queryMs.toFixed(1)} ms</dd>
          </dl>}
          {result && <p data-hood-note>A court family loads only the rule eras its deaths use. An edit or your own family
            loads every era, as the committed store does.</p>}
        </section>}
        {rows.map(([label, description, source]) => <details data-hood-row="" key={label}>
          <summary>{label}</summary>
          <p>{description}</p>
          {source === packagePath && <code>{wasmPackage}@{dependencies[wasmPackage]}</code>}
          {/* A new tab, so a family typed in here, which lives only in this tab, isn't lost. */}
          <a class="hood-source" href={`${repoFiles}${source}`} target="_blank" rel="noopener noreferrer">{pathText(source)}</a>
          {source === holdingsPath && <pre role="region" aria-label={source} tabIndex={0}>{holdingsCypher.trim()}</pre>}
        </details>)}
        <p>The tab checks an edit in a separate graph before it replaces the current graph.</p>
      </div>
    </details>
  </section>;
}

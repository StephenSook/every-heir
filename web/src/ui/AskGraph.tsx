import { Fragment } from 'preact';
import { useEffect, useId, useLayoutEffect, useMemo, useRef, useState } from 'preact/hooks';
import { questions } from 'virtual:readme-facts';
import type { AskRequest, AskResponse, WorkerResponse } from '../engine/protocol';
import { dateText } from './answer';
import { mergeQueryPaths, readQueryPath, type QueryPath } from './query-path';
import { layoutPathDiagram } from './share-diamond';
import { PathDiagram, useDiagramMeasure } from './ShareDiamond';
import './ask-graph.css';

// The "Questions the graph answers" table in docs/engine.md, read at build time.
export const askPresets = questions;

// What a preset's answer on this page leaves out, shown with the loaded query.
export const presetNotes: Readonly<Record<string, string>> = {
  // The land runs holdings_unclear beside holdings; this preset runs holdings alone, as the README's relate line does.
  'holdings.cypher': "This query doesn't check for a death whose date range covers the date. The next question does.",
  // The page replays one family, loading only the eras its recorded deaths settled under.
  'election_eras.cypher': "Unedited, this page holds only the rule eras this family's deaths were settled under. An edit or your own family loads every era, and the full store in the repo holds every era.",
  // A route over child and marriage links isn't why anyone holds a share, and it names no legal relationship.
  'questions/owner_route.cypher': "This shows how the records link each owner to the first holder, one shortest route each, looking 30 links out. Another route may be as short. It isn't why anyone holds a share, and it names no legal relationship. On a date inside a death's date range it returns no rows.",
};

// Questions that read shares without checking for a death whose date range covers the date. On a
// date the land refuses, they load but don't run themselves: the shares they would show are ones
// the land won't show.
export const skipsUnclearCheck: ReadonlySet<string> = new Set(['holdings.cypher', 'questions/owner_route.cypher']);

// The presets whose $x is a person, the one whose death the question reads ((x:Person {id: $x})).
// While one of them is in the box as loaded, $x is a picker of the family's people by name, so no
// one has to know an id like jj-reed. A query typed or edited by hand gets a text field.
export const personPresets: ReadonlyMap<string, ReadonlySet<string>> = new Map(
  ['descendants.cypher', 'spouses.cypher', 'sum_shares.cypher'].map((file) => [file, new Set(['x'])]));

// The preset whose settled column the page explains in words: why each death is not settled.
export const deathsPreset = 'deaths.cypher';

// A picker's people by name, with the id after any name two people share, so each choice is one person.
export function personChoices(people: readonly { id: string; name: string }[]) {
  const counts = new Map<string, number>();
  for (const { name } of people) counts.set(name, (counts.get(name) ?? 0) + 1);
  return people.map(({ id, name }) => ({ id, label: counts.get(name)! > 1 ? `${name} (${id})` : name }));
}

export function queryParameters(statement: string): string[] {
  // Skip comments, strings and quoted identifiers before looking for a parameter.
  const tokens = /\/\/[^\r\n]*|\/\*[\s\S]*?(?:\*\/|$)|'(?:\\[\s\S]|[^'\\])*'|"(?:\\[\s\S]|[^"\\])*"|`(?:``|[^`])*`|\$(?:([\p{ID_Start}_][\p{ID_Continue}]*)|`((?:``|[^`])+)`)/gu;
  const names = new Set<string>();
  for (const [, plain, quoted] of statement.matchAll(tokens)) {
    if (plain !== undefined) names.add(plain);
    else if (quoted !== undefined) names.add(quoted.replaceAll('``', '`'));
  }
  return [...names];
}

// The years the land's slider can show, or null for a family with no recorded death, whose land
// has one view and no dates.
// start: the slider's first stop, which the land opens even when it falls before first.
export type LinkYears = { first: number; last: number; start?: string } | null;

// The date a person link opens the land on: the date the query read, or the land's last date when
// the query read a later one. A date before the land's first year, any date for a family with no
// dates, and anything that isn't a real calendar date are left out, as the land would ignore them.
export function linkDate(asof: string | undefined, years?: LinkYears): string | undefined {
  if (!asof || !/^\d{4}-\d{2}-\d{2}$/.test(asof) || new Date(asof).toJSON()?.slice(0, 10) !== asof
    || years === null) return undefined;
  if (!years) return asof;
  if (asof === years.start) return asof;
  const year = Number(asof.slice(0, 4));
  if (year > years.last) return `${years.last}-12-31`;
  return year < years.first ? undefined : asof;
}

// A person's paths on the land, in the family the query read (named unless it's Reed's, the one
// the page opens on), on linkDate's date.
export function personLink(id: string, asof: string | undefined, family?: string, years?: LinkYears): string {
  const date = linkDate(asof, years);
  const query = [family ? `family=${encodeURIComponent(family)}` : '', date ? `asof=${date}` : ''].filter(Boolean).join('&');
  return `#/owner/${encodeURIComponent(id)}${query ? `?${query}` : ''}`;
}

// A preset file opens with comment lines that explain it. The box shows the query from its first
// line of Cypher, and the comments go behind "About this query".
export function splitQuery(statement: string): { about: string; query: string } {
  const lines = statement.split('\n');
  let start = 0;
  while (start < lines.length && (!lines[start].trim() || lines[start].trim().startsWith('//'))) start++;
  if (start === lines.length) return { about: '', query: statement };
  return {
    about: lines.slice(0, start).map((line) => line.trim().replace(/^\/\/\s?/, '')).filter(Boolean).join(' '),
    query: lines.slice(start).join('\n'),
  };
}

function cellText(value: unknown): string {
  if (value === null || value === undefined) return 'null';
  if (typeof value !== 'object') return String(value);
  return JSON.stringify(value, (_key, item: unknown) => typeof item === 'bigint' ? item.toString() : item);
}

// The worker sends up to 100 rows. Drawing every path would bury the table, so the first few are
// drawn and the table keeps them all.
const drawnPaths = 3;
// Keep the merged drawing small enough to follow without scrolling past dozens of named boxes.
const maxMergedNodes = 24;

// Each Ask run's id, counted across the page so no two runs share one.
let askRuns = 0;

// Whether a box that scrolls sideways is wider inside than it shows, kept up to date as the box or
// what's in it changes size. `key` changes with what's in it.
function useOverflow<T extends HTMLElement>(key: unknown) {
  const ref = useRef<T>(null);
  const [over, setOver] = useState(false);
  useLayoutEffect(() => {
    const element = ref.current;
    if (!element) {
      setOver(false);
      return;
    }
    const check = () => setOver(element.scrollWidth > element.clientWidth + 1);
    check();
    const observer = new ResizeObserver(check);
    observer.observe(element);
    if (element.firstElementChild) observer.observe(element.firstElementChild);
    return () => observer.disconnect();
  }, [key]);
  return [ref, over] as const;
}

// A box's own line saying it scrolls, shown only while it is wider inside than it shows.
function ScrollHint({ id, over, what }: { id: string; over: boolean; what: string }) {
  return over ? <p class="ask-scroll-hint" id={id}>Scroll sideways to see {what}.</p> : null;
}

// A path's text in pieces, each box and each link whole: "(J. J. Reed)", "-[:PASSED_TO 1/2]->", ...
export function pathPieces(text: string): string[] {
  return text.split(/(?<!<)(?=<?-\[:)|(?<=\]->?)(?=\()/);
}

// A path's text, with a place to break the line between each box and link, so a long route wraps in
// its cell. A link stays on one line, and a long name may still break at its spaces. The text itself is
// the same.
function PathText({ text }: { text: string }) {
  return <>{pathPieces(text).map((piece, index) => <Fragment key={index}>{index > 0 && <wbr />}
    {/^<?-\[/.test(piece) ? <span class="ask-path-link">{piece}</span> : piece}</Fragment>)}</>;
}

function ResultPaths({ paths }: { paths: ReadonlyMap<unknown, QueryPath> }) {
  const measure = useDiagramMeasure();
  const id = useId();
  const [showMerged, setShowMerged] = useState(false);
  const graph = useMemo(() => paths.size > 1 ? mergeQueryPaths(paths.values()) : undefined, [paths]);
  const tooLarge = !!graph && graph.nodes.length > maxMergedNodes;
  const merged = showMerged && !tooLarge ? graph : undefined;
  const drawings = useMemo(() => {
    if (merged) return [{ drawing: layoutPathDiagram(merged.nodes, merged.edges, measure), label: `All ${paths.size} paths as one graph` }];
    return Array.from(paths.values()).slice(0, drawnPaths).map(({ nodes, edges, label }) =>
      ({ drawing: layoutPathDiagram(nodes, edges, measure), label }));
  }, [merged, paths, measure]);
  const [box, over] = useOverflow<HTMLDivElement>(merged ? drawings : undefined);
  const diagrams = drawings.map(({ drawing, label }, index) => <PathDiagram key={index} drawing={drawing} label={label} />);
  return <div class="ask-paths">
    {graph && <div class="ask-paths-controls">
      {!merged && paths.size > drawnPaths && <p class="ask-paths-note">{drawnPaths} of {paths.size} paths drawn. The table has them all.</p>}
      {/* Two action labels, not a pressed state: the label says what pressing does. */}
      <button class="record-action" type="button" disabled={tooLarge}
        onClick={() => setShowMerged((shown) => !shown)}>
        {tooLarge ? 'Too large for one graph' : merged ? 'Draw each path' : 'Draw as one graph'}
      </button>
    </div>}
    {/* The graph takes the full width above the table. Where it is still wider than that, as on a
        phone, a line says so and the box scrolls. */}
    {merged ? <>
      <ScrollHint id={`${id}-hint`} over={over} what="the whole graph" />
      <div ref={box} class="ask-merged-path" tabIndex={0} role="group" aria-label="Merged path drawing"
        aria-describedby={over ? `${id}-hint` : undefined}>{diagrams}</div>
    </> : <div class="ask-path-drawings">{diagrams}</div>}
  </div>;
}

export function AskGraph({ defaults, send, scope = '', people = [], family, familyTitle, years, unclearDate = false, reveal = false,
  explainDeaths }: {
  defaults: Readonly<Record<string, string | undefined>>;
  // Opened from a link to this box (a path's "Run it in Ask the graph"): it scrolls to the top of the
  // page's view and takes focus on its heading.
  reveal?: boolean;
  send: (request: AskRequest) => Promise<WorkerResponse>;
  // The family and date the graph holds. A result shows only for the scope it was read in, so a
  // new family or date never shows rows from another graph, not even for one render, and a reply
  // still on its way for the old scope never shows. The question stays, so it can be run again.
  scope?: string;
  // The family's people. A result cell holding exactly one's id links to that person's paths, and a
  // preset's person parameter picks one by name.
  people?: readonly { id: string; name: string }[];
  // Why each of these people's deaths is not settled, in words, by person id (death-status.ts). Asked
  // only for the deaths question's own result, as loaded: its settled false then reads in these words.
  // The signal aborts once that result is replaced or the box leaves the page, so no further reads go out.
  explainDeaths?: (ids: readonly string[], signal: AbortSignal) => Promise<ReadonlyMap<string, string>>;
  // The court family the graph holds, for its links, or nothing for Reed, the one the page opens on.
  family?: string;
  // Its title, which an empty answer names: the graph holds this one family, so a question about
  // someone in another gets no rows.
  familyTitle?: string;
  // The years the land can show, so a link never names a date the land would ignore.
  years?: LinkYears;
  // The land refuses this date: a death's date range covers it.
  unclearDate?: boolean;
}) {
  // The values and scope as they are now, for a preset whose reply arrives after they changed.
  const latest = useRef({ defaults, scope, unclearDate });
  latest.current = { defaults, scope, unclearDate };
  const id = useId();
  const [statement, setStatement] = useState('');
  // The preset whose query is in the box, until the query is edited, and its comment lines.
  const [preset, setPreset] = useState('');
  const [about, setAbout] = useState('');
  const resultsRef = useRef<HTMLElement>(null);
  const formRef = useRef<HTMLFormElement>(null);
  // Set when a preset needs a value no default gives: the first empty field takes focus.
  const [askFor, setAskFor] = useState(0);
  const note = preset ? presetNotes[preset] : undefined;
  const [overrides, setOverrides] = useState<Record<string, string>>({});
  // A result, the scope it was read in, and the preset whose query it ran as loaded, if it did: a
  // query typed or edited by hand has none.
  const [read, setRead] = useState<{ scope: string; reply: AskResponse; asof?: string; from?: string }>();
  const result = read?.scope === scope ? read.reply : undefined;
  const persons = useMemo(() => new Set(people.map(({ id }) => id)), [people]);
  const choices = useMemo(() => personChoices(people), [people]);
  // The words for the deaths question's settled false, tied to the one result they were read for.
  const [why, setWhy] = useState<{ read: typeof read; words: ReadonlyMap<string, string> }>();
  const settledWords = why && why.read === read ? why.words : undefined;
  useEffect(() => {
    const current = read;
    if (!current || current.from !== deathsPreset || current.reply.kind !== 'ask_result' || !explainDeaths) return;
    const ids = current.reply.rows.flatMap((row) => row.settled === false && typeof row.id === 'string' ? [row.id] : []);
    if (!ids.length) return;
    const reading = new AbortController();
    explainDeaths(ids, reading.signal).then((words) => { if (!reading.signal.aborted) setWhy({ read: current, words }); }, () => undefined);
    return () => reading.abort();
  }, [read]);
  const paths = useMemo(() => {
    const found = new Map<unknown, QueryPath>();
    if (result?.kind !== 'ask_result') return found;
    for (const row of result.rows) {
      for (const column of result.columns) {
        const value = row[column];
        const path = readQueryPath(value);
        if (path) found.set(value, path);
      }
    }
    return found;
  }, [result]);
  const [tableBox, tableOver] = useOverflow<HTMLDivElement>(result);
  // Where the person links open the land, when that isn't the date the query read.
  const linked = result?.kind === 'ask_result'
    && result.rows.some((row) => result.columns.some((column) => typeof row[column] === 'string' && persons.has(row[column] as string)));
  const opened = linked && read?.asof && years ? linkDate(read.asof, years) : undefined;
  const movedTo = opened && opened !== read?.asof ? opened : undefined;
  const beforeLand = linked && read?.asof && years && !opened && /^\d{4}/.test(read.asof)
    && Number(read.asof.slice(0, 4)) < years.first;
  const [running, setRunning] = useState(false);
  // A preset is loading: the box holds still, so nothing typed now is replaced when it arrives.
  const [loading, setLoading] = useState(false);
  const busy = running || loading;
  const names = useMemo(() => queryParameters(statement), [statement]);
  const fields = names.map((name) => ({
    name,
    value: Object.hasOwn(overrides, name) ? overrides[name] : Object.hasOwn(defaults, name) ? defaults[name] ?? '' : '',
  }));

  const chosen = useRef('');
  // The id of the run the Stop button stops.
  const runId = useRef(0);
  // Set once anything is typed in the box: the opening question then leaves the box alone.
  const typed = useRef(false);
  // A preset loads its query and runs it at once with the graph's own values, when it has one for
  // every parameter. A click brings the result into view; the first preset runs when the box opens.
  async function select(file: string, show = true) {
    chosen.current = file;
    setPreset('');
    setRead(undefined);
    setLoading(true);
    try {
      const reply = await send({ kind: 'ask_preset', file }).finally(() => setLoading(false));
      if (chosen.current !== file) return;
      // The date or family may have changed while the question loaded: run it for the new one.
      const { defaults: now, scope: asked, unclearDate: unclear } = latest.current;
      if (reply.kind !== 'ask_preset' || reply.file !== file) throw new Error('The question did not load.');
      const { about: comments, query } = splitQuery(reply.statement);
      setStatement(query);
      setAbout(comments);
      setPreset(file);
      setOverrides({});
      if (unclear && skipsUnclearCheck.has(file)) return;
      const values = queryParameters(query).map((name) => [name, now[name] ?? ''] as const);
      if (values.some(([, value]) => !value)) { setAskFor((count) => count + 1); return; }
      await run(query, Object.fromEntries(values), asked, show, file);
    } catch (error) {
      if (chosen.current !== file) return;
      setRead({ scope: latest.current.scope, reply: { kind: 'ask_error', code: 'query_error',
        message: error instanceof Error ? error.message : String(error) } });
    }
  }

  // from: the preset whose query this is, as loaded. The box's own preset is cleared the moment the
  // query is typed over, so a hand-written query runs with none.
  async function run(query = statement, parameters = Object.fromEntries(fields.map(({ name, value }) => [name, value])),
    asked = scope, show = false, from = preset) {
    if (running || !query.trim()) return;
    setRead(undefined);
    setRunning(true);
    // The date a person link opens: the one the query read, or the graph's own.
    const asof = parameters.as_of ?? defaults.as_of;
    // This run's id, which Stop names, so Stop ends this run even while it waits behind another request.
    const id = ++askRuns;
    runId.current = id;
    try {
      const reply = await send({ kind: 'ask', statement: query, parameters, id });
      if (reply.kind === 'ask_result' || reply.kind === 'ask_error') setRead({ scope: asked, reply, asof, ...from ? { from } : {} });
      else throw new Error(reply.kind === 'fatal' ? reply.message : 'The query did not return a result.');
    } catch (error) {
      setRead({ scope: asked, reply: { kind: 'ask_error', code: 'query_error',
        message: error instanceof Error ? error.message : String(error) } });
    } finally {
      setRunning(false);
      if (show) setShown((count) => count + 1);
    }
  }

  // Bring the result into view after a preset click, when it isn't already.
  const [shown, setShown] = useState(0);
  useLayoutEffect(() => {
    const section = resultsRef.current;
    if (!shown || !section) return;
    const top = section.getBoundingClientRect().top;
    const header = document.querySelector('.site-header')?.getBoundingClientRect().bottom ?? 0;
    if (top >= header && top <= innerHeight - 160) return;
    section.scrollIntoView({ block: 'start', behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' });
  }, [shown]);

  useLayoutEffect(() => {
    if (!askFor) return;
    const inputs = formRef.current?.querySelectorAll<HTMLInputElement | HTMLSelectElement>('.ask-fields :is(input, select)') ?? [];
    [...inputs].find((input) => !input.value)?.focus();
  }, [askFor]);

  // After the date or family changes, an unedited preset runs again for the new graph, once the
  // box is free. A preset that skips the date-range check doesn't run on a date the land refuses.
  useEffect(() => {
    if (!preset || running || loading || read?.scope === scope) return;
    if (unclearDate && skipsUnclearCheck.has(preset)) return;
    if (fields.some(({ value }) => !value)) return;
    void run(statement, Object.fromEntries(fields.map(({ name, value }) => [name, value])), scope);
  }, [scope, running, loading]);

  // The box opens with the first question run, or on a date the land refuses, the question that
  // finds the death whose date range covers it. This runs after the box is first drawn, so text
  // typed or a question picked before it keeps the box: the opening question would replace it.
  useEffect(() => {
    if (typed.current || chosen.current) return;
    const first = askPresets.find(({ file }) => !(unclearDate && skipsUnclearCheck.has(file)));
    if (first) void select(first.file, false);
  }, []);

  const box = useRef<HTMLElement>(null);
  useLayoutEffect(() => {
    if (!reveal) return;
    box.current!.querySelector('h2')!.focus({ preventScroll: true });
    box.current!.scrollIntoView({ block: 'start' });
  }, [reveal]);

  // aria-label, not aria-labelledby, on these regions and the table: the axe check crashed
  // Playwright's Firefox on the labelled versions once a result was on screen (a test-tool crash,
  // as in Under the hood, not one users meet).
  return <section class="ask-graph" aria-label="Ask the graph" ref={box}>
    <h2 tabIndex={-1}>Ask the graph</h2>
    <ul class="ask-presets" role="list" aria-label="Preset questions">
      {askPresets.map(({ question, file }) => <li key={file}>
        {/* aria-disabled, not disabled: a disabled button drops focus, and a click starts a run.
            Pressed: this question's query is the one in the box, as loaded. One that failed to load,
            or was typed over, isn't. */}
        <button type="button" aria-pressed={preset === file} aria-disabled={busy}
          onClick={() => { if (!busy) void select(file); }}>{question}</button>
      </li>)}
    </ul>
    <form ref={formRef} autoComplete="off" onSubmit={(event) => { event.preventDefault(); if (!loading) void run(); }}>
      {preset && about && <details class="ask-about">
        <summary>About this query</summary>
        <p>{about}</p>
      </details>}
      <label htmlFor={`${id}-query`}>Cypher query</label>
      <textarea id={`${id}-query`} rows={8} value={statement} readOnly={busy}
        aria-describedby={note ? `${id}-note` : undefined}
        spellcheck={false} autoCapitalize="off" autoCorrect="off" onInput={(event) => {
          typed.current = true;
          chosen.current = '';
          setPreset('');
          setStatement(event.currentTarget.value);
          setRead(undefined);
        }} />
      {note && <p class="ask-note" id={`${id}-note`}>{note}</p>}
      {fields.length > 0 && <div class="ask-fields">
        {fields.map(({ name, value }) => {
          const change = (next: string) => {
            setOverrides((previous) => ({ ...previous, [name]: next }));
            setRead(undefined);
          };
          // A preset's person by name, while the preset is in the box as loaded; the query still gets
          // the id. Held still while a question loads or runs, so the result below is always the
          // chosen person's.
          if (personPresets.get(preset)?.has(name) && choices.length) {
            const chosenLabel = choices.find((choice) => choice.id === value)?.label;
            return <label key={name}>
              {`$${name}`}
              <select value={value} required disabled={busy} onChange={(event) => change(event.currentTarget.value)}>
                <option value="">Choose a person</option>
                {choices.map(({ id, label }) => <option key={id} value={id}>{label}</option>)}
                {/* A value the family has no person for stays as it is, so the box never shows a different one. */}
                {value && !persons.has(value) && <option value={value}>{value}</option>}
              </select>
              {/* A long name may not fit the closed picker on a phone (Bell's unnamed children differ
                  only at the end), so it is written out in full under it. */}
              {chosenLabel && chosenLabel.length > 24 && <span class="ask-picked" aria-hidden="true">{chosenLabel}</span>}
            </label>;
          }
          return <label key={name}>
            {`$${name}`}
            <input value={value} required readOnly={busy} spellcheck={false} autoCapitalize="off" autoCorrect="off"
              onInput={(event) => change(event.currentTarget.value)} />
          </label>;
        })}
      </div>}
      <button class="record-action" type="submit" disabled={!statement.trim()} aria-disabled={busy}>Run</button>
      {running && <button type="button" onClick={() => { void send({ kind: 'ask_stop', id: runId.current }); }}>Stop</button>}
    </form>
    <section ref={resultsRef} aria-label="Results">
      <h3>Results</h3>
      <div role="status">
        {running && 'Running query.'}
        {result?.kind === 'ask_result' && (result.rows.length === 0
          ? `No rows.${familyTitle ? ` This graph holds one family, ${familyTitle}.` : ''}` :
          `${result.rows.length} ${result.rows.length === 1 ? 'row' : 'rows'} shown.${result.cut ? ` ${result.cut} more left out.` : ''}`)}
      </div>
      {result?.kind === 'ask_error' && <p class="ask-error" role="alert">{result.message}</p>}
      {result?.kind === 'ask_result' && result.columns.length > 0 && <div class={paths.size ? 'ask-path-results' : undefined}>
        {paths.size > 0 && <ResultPaths paths={paths} />}
        <ScrollHint id={`${id}-table-hint`} over={tableOver} what="every column" />
        <div ref={tableBox} class="ask-table" tabIndex={0} role="group" aria-label="Query result table"
          aria-describedby={tableOver ? `${id}-table-hint` : undefined}>
          <table class="record-table" aria-label="Results">
            <thead><tr>{result.columns.map((column, index) => <th key={index} scope="col">{column}</th>)}</tr></thead>
            <tbody>{result.rows.map((row, index) => <tr key={index}>
              {result.columns.map((column, cell) => {
                const value = Object.hasOwn(row, column) ? row[column] : null;
                // A death's settled false, with why in plain words, where the row names the person.
                const why = column === 'settled' && value === false && typeof row.id === 'string'
                  ? settledWords?.get(row.id) : undefined;
                if (why) return <td key={cell} data-settled-why><span class="ask-cell-prose">false. {why}</span></td>;
                const path = paths.get(value);
                // A route and its steps wrap in their cells, so the table fits the page's width.
                if (path) return <td key={cell} class="ask-cell-wrap"><PathText text={path.text} /></td>;
                if (column === 'steps' && typeof value === 'string') return <td key={cell} class="ask-cell-wrap">{value}</td>;
                return <td key={cell}>{typeof value === 'string' && persons.has(value)
                  ? <a class="text-target" href={personLink(value, read?.asof, family, years)}>{value}</a>
                  : cellText(value)}</td>;
              })}
            </tr>)}</tbody>
          </table>
        </div>
      </div>}
      {movedTo && <p class="ask-note">The person links ask for {dateText(movedTo)}, the land's last date.</p>}
      {beforeLand && years && <p class="ask-note">The land starts in {years.first}, so the person links carry no date.</p>}
    </section>
  </section>;
}

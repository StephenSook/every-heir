import { useId, useMemo, useRef, useState } from 'preact/hooks';
import { questions } from 'virtual:readme-facts';
import type { AskRequest, AskResponse, WorkerResponse } from '../engine/protocol';
import { dateText } from './answer';
import './ask-graph.css';

// The README's "Questions the graph answers" table, read at build time.
export const askPresets = questions;

// What a preset's answer on this page leaves out, shown with the loaded query.
export const presetNotes: Readonly<Record<string, string>> = {
  // The land runs holdings_unclear beside holdings; this preset runs holdings alone, as the README's relate line does.
  'holdings.cypher': "This query doesn't check for a death whose date range covers the date. The next question does.",
  // The page replays one family, loading only the eras its recorded deaths settled under.
  'election_eras.cypher': "This page holds only the rule eras this family's deaths were settled under. The full store in the repo holds every era.",
};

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
export type LinkYears = { first: number; last: number } | null;

// The date a person link opens the land on: the date the query read, or the land's last date when
// the query read a later one. A date before the land's first year, any date for a family with no
// dates, and anything that isn't a real calendar date are left out, as the land would ignore them.
export function linkDate(asof: string | undefined, years?: LinkYears): string | undefined {
  if (!asof || !/^\d{4}-\d{2}-\d{2}$/.test(asof) || new Date(asof).toJSON()?.slice(0, 10) !== asof
    || years === null) return undefined;
  if (!years) return asof;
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

function cellText(value: unknown): string {
  if (value === null || value === undefined) return 'null';
  if (typeof value !== 'object') return String(value);
  return JSON.stringify(value, (_key, item: unknown) => typeof item === 'bigint' ? item.toString() : item);
}

export function AskGraph({ defaults, send, scope = '', people = [], family, years }: {
  defaults: Readonly<Record<string, string | undefined>>;
  send: (request: AskRequest) => Promise<WorkerResponse>;
  // The family and date the graph holds. A result shows only for the scope it was read in, so a
  // new family or date never shows rows from another graph, not even for one render, and a reply
  // still on its way for the old scope never shows. The question stays, so it can be run again.
  scope?: string;
  // The family's person ids. A result cell holding exactly one links to that person's paths.
  people?: readonly string[];
  // The court family the graph holds, for its links, or nothing for Reed, the one the page opens on.
  family?: string;
  // The years the land can show, so a link never names a date the land would ignore.
  years?: LinkYears;
}) {
  const id = useId();
  const [statement, setStatement] = useState('');
  // The preset whose query is in the box, until the query is edited.
  const [preset, setPreset] = useState('');
  const note = preset ? presetNotes[preset] : undefined;
  const [overrides, setOverrides] = useState<Record<string, string>>({});
  const [read, setRead] = useState<{ scope: string; reply: AskResponse; asof?: string }>();
  const result = read?.scope === scope ? read.reply : undefined;
  const persons = useMemo(() => new Set(people), [people]);
  // Where the person links open the land, when that isn't the date the query read.
  const linked = result?.kind === 'ask_result'
    && result.rows.some((row) => result.columns.some((column) => typeof row[column] === 'string' && persons.has(row[column] as string)));
  const opened = linked && read?.asof && years ? linkDate(read.asof, years) : undefined;
  const movedTo = opened && opened !== read?.asof ? opened : undefined;
  const beforeLand = linked && read?.asof && years && !opened && /^\d{4}/.test(read.asof)
    && Number(read.asof.slice(0, 4)) < years.first;
  const [running, setRunning] = useState(false);
  const names = useMemo(() => queryParameters(statement), [statement]);
  const fields = names.map((name) => ({
    name,
    value: Object.hasOwn(overrides, name) ? overrides[name] : Object.hasOwn(defaults, name) ? defaults[name] ?? '' : '',
  }));

  const chosen = useRef('');
  async function select(file: string) {
    chosen.current = file;
    setPreset('');
    setRead(undefined);
    const asked = scope;
    try {
      const reply = await send({ kind: 'ask_preset', file });
      if (chosen.current !== file) return;
      if (reply.kind !== 'ask_preset' || reply.file !== file) throw new Error('The question did not load.');
      setStatement(reply.statement);
      setPreset(file);
      setOverrides({});
    } catch (error) {
      if (chosen.current !== file) return;
      setRead({ scope: asked, reply: { kind: 'ask_error', code: 'query_error',
        message: error instanceof Error ? error.message : String(error) } });
    }
  }

  async function run() {
    if (running || !statement.trim()) return;
    setRead(undefined);
    setRunning(true);
    const asked = scope;
    // The date a person link opens: the one the query read, or the graph's own.
    const asof = fields.find(({ name }) => name === 'as_of')?.value ?? defaults.as_of;
    try {
      const reply = await send({
        kind: 'ask', statement, parameters: Object.fromEntries(fields.map(({ name, value }) => [name, value])),
      });
      if (reply.kind === 'ask_result' || reply.kind === 'ask_error') setRead({ scope: asked, reply, asof });
      else throw new Error(reply.kind === 'fatal' ? reply.message : 'The query did not return a result.');
    } catch (error) {
      setRead({ scope: asked, reply: { kind: 'ask_error', code: 'query_error',
        message: error instanceof Error ? error.message : String(error) } });
    } finally {
      setRunning(false);
    }
  }

  return <section class="ask-graph" aria-labelledby={`${id}-title`}>
    <h2 id={`${id}-title`}>Ask the graph</h2>
    <ul class="ask-presets" role="list" aria-label="Preset questions">
      {askPresets.map(({ question, file }) => <li key={file}>
        <button type="button" disabled={running} onClick={() => { void select(file); }}>{question}</button>
      </li>)}
    </ul>
    <form autoComplete="off" onSubmit={(event) => { event.preventDefault(); void run(); }}>
      <label htmlFor={`${id}-query`}>Cypher query</label>
      <textarea id={`${id}-query`} rows={8} value={statement} readOnly={running}
        aria-describedby={note ? `${id}-note` : undefined}
        spellcheck={false} autoCapitalize="off" autoCorrect="off" onInput={(event) => {
          chosen.current = '';
          setPreset('');
          setStatement(event.currentTarget.value);
          setRead(undefined);
        }} />
      {note && <p class="ask-note" id={`${id}-note`}>{note}</p>}
      {fields.length > 0 && <div class="ask-fields">
        {fields.map(({ name, value }) => <label key={name}>
          {`$${name}`}
          <input value={value} required readOnly={running} spellcheck={false} autoCapitalize="off" autoCorrect="off"
            onInput={(event) => {
              const next = event.currentTarget.value;
              setOverrides((previous) => ({ ...previous, [name]: next }));
              setRead(undefined);
            }} />
        </label>)}
      </div>}
      <button class="record-action" type="submit" disabled={!statement.trim()} aria-disabled={running}>Run</button>
      {running && <button type="button" onClick={() => { void send({ kind: 'ask_stop' }); }}>Stop</button>}
    </form>
    <section aria-labelledby={`${id}-results`}>
      <h3 id={`${id}-results`}>Results</h3>
      <div role="status">
        {running && 'Running query.'}
        {result?.kind === 'ask_result' && (result.rows.length === 0 ? 'No rows.' :
          `${result.rows.length} ${result.rows.length === 1 ? 'row' : 'rows'} shown.${result.cut ? ` ${result.cut} more left out.` : ''}`)}
      </div>
      {result?.kind === 'ask_error' && <p class="ask-error" role="alert">{result.message}</p>}
      {result?.kind === 'ask_result' && result.columns.length > 0 &&
        <div class="ask-table" tabIndex={0} role="group" aria-label="Query result table">
          <table class="record-table" aria-labelledby={`${id}-results`}>
            <thead><tr>{result.columns.map((column, index) => <th key={index} scope="col">{column}</th>)}</tr></thead>
            <tbody>{result.rows.map((row, index) => <tr key={index}>
              {result.columns.map((column, cell) => {
                const value = Object.hasOwn(row, column) ? row[column] : null;
                return <td key={cell}>{typeof value === 'string' && persons.has(value)
                  ? <a href={personLink(value, read?.asof, family, years)}>{value}</a> : cellText(value)}</td>;
              })}
            </tr>)}</tbody>
          </table>
        </div>}
      {movedTo && <p class="ask-note">The person links open the land on {dateText(movedTo)}, its last date.</p>}
      {beforeLand && years && <p class="ask-note">The land starts in {years.first}, so the person links open it on the date it
        shows now.</p>}
    </section>
  </section>;
}

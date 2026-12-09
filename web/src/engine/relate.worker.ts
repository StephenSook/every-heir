import init, { type RelateDb } from '@relate/relate-wasm';
import wasmUrl from '@relate/relate-wasm/relate_bg.wasm?url';
import { isWasmTrap } from './trap';
import type { FamilyExport } from './export-types';
import {
  originalHoldingsDate, type AskRequest, type AskResponse, type BothWays, type BothWaysBranch, type GraphSize, type Snapshot,
  type WorkerRequest, type WorkerResponse,
} from './protocol';
import { unboundedPath, unboundedPathMessage } from './ask-guard';
import { parseExactJson } from './rational';
import { loadCypher, loadedCypherFiles } from './queries';
import { Replay } from './replay';
import { query, ReplayRefusal } from './graph';
import { readRefusalQuotes, whatIfStopped } from './refusal-law';
import { readHood } from './hood';
import { readLeftOut } from './left-out';
import { bothWaysQuestion, type BothWaysQuestion } from './both-ways';
import { OwnFamily } from './own-family';
import { openRulesStore, rulesExportSha } from './rules-store';
import { checkRuleBook, ruleEraChoices, ruleQuote } from './rule-book';
import { openLawStore, searchQuotes, walkLines } from './search';
import { parseExport } from './verify';
import { readRelateVersion } from './version';
import { readStateWorksheet } from './state-worksheet';
import refusalText from '../../../docs/refusals.json';

const worker = self as unknown as DedicatedWorkerGlobalScope;
const wordingByCode = new Map(refusalText.refusals.map(({ code, reason, fix }) => [code, { code, reason, fix }]));

async function start(wasm?: ArrayBuffer): Promise<WorkerResponse> {
  const before = performance.now();
  const wasmBytes = wasm?.byteLength;
  const url = new URL(wasmUrl, import.meta.url);
  await init({ module_or_path: wasm ?? url });
  const initMs = performance.now() - before;
  return { kind: 'ready', version: readRelateVersion(loadCypher('engine_version')), initMs,
    ...(wasmBytes === undefined ? {} : { wasmBytes }) };
}

// A message as its own sentence: capital first, closing mark last.
function sentence(text: string) {
  const opened = text.charAt(0).toUpperCase() + text.slice(1);
  return /[.?!]$/.test(opened) ? opened : `${opened}.`;
}

// ownWords: a what-if's refusal, which gives the settle port's own sentence for each code, naming the
// people, and its fix, in place of the catalogue's. Every other refusal keeps the catalogue's words
// (the form's alert, which the film reads, among them).
function reportFailure(error: unknown, ownWords = false): WorkerResponse {
  if (isWasmTrap(error)) {
    return { kind: 'fatal', message: 'The engine stopped. Reload to start it again.' };
  }
  const message = error instanceof Error ? error.message : String(error);
  const codes = error instanceof ReplayRefusal ? error.codes
    : message.includes('integer out of range') ? ['share_arithmetic_out_of_range'] : [];
  const about = error instanceof ReplayRefusal ? error.about : [];
  const laws = error instanceof ReplayRefusal ? error.laws : [];
  const messages = ownWords && error instanceof ReplayRefusal ? error.messages : [];
  const fixes = ownWords && error instanceof ReplayRefusal ? error.fixes : [];
  // Each block keeps the catalogue's reason and fix, names the person it is about, and quotes the
  // statute that decides it, where one does. Where the port gives its own sentence, that sentence
  // names the person, so it stands in for the reason and the separate name.
  const reasons = codes.flatMap((code, index) => {
    const wording = wordingByCode.get(code);
    const own = messages[index];
    const who = own ? null : about[index];
    const law = laws[index];
    return wording ? [{ ...wording, ...(own ? { reason: sentence(own), fix: fixes[index] || wording.fix } : {}),
      ...(who ? { about: who } : {}),
      ...(law ? { law: { sentence: law.sentence, cite: law.cite, url: law.url } } : {}) }] : [];
  });
  if (reasons.length && reasons.length === codes.length) {
    const death = error instanceof ReplayRefusal ? error.death : null;
    const loop = error instanceof ReplayRefusal ? error.loop : undefined;
    return { kind: 'refused', ...reasons[0], reasons, detail: { message, death, codes, ...(loop ? { loop } : {}) } };
  }
  return { kind: 'fatal', message };
}

let startup: Promise<WorkerResponse> | undefined;
let candidate: FamilyExport | undefined;
let current: Replay | undefined;
let undo: Replay | undefined;
// Whether current and undo hold an edited family, as the page's own edited flag runs (Land.tsx).
let currentEdited = false;
let undoEdited = false;
let own: OwnFamily | undefined;
let ownDraft: OwnFamily | undefined;
let courtConstraints: number | undefined;
// The rules store with its full-text index, opened at the first law search and kept.
let lawStore: RelateDb | undefined;
let fatal = false;

function readCourtConstraints(): number {
  let rules: ReturnType<typeof openRulesStore> | undefined = openRulesStore();
  try {
    return query(rules, 'store_constraints').length;
  } catch (error) {
    if (isWasmTrap(error)) rules = undefined;
    throw error;
  } finally {
    rules?.free();
  }
}

// The size of a replay's graph, from the same store reads Under the hood counts.
function graphSize(graph: Replay | OwnFamily): GraphSize {
  const db = graph instanceof OwnFamily ? graph['db'] : graph['db'];
  return { nodes: query(db, 'store_nodes').length, relationships: query(db, 'store_relationships').length };
}

function snapshot(graph: Pick<Replay, 'holdings'>, asof: string): Snapshot {
  const before = performance.now();
  return { kind: 'holdings', asof, ...graph.holdings(asof), queryMs: performance.now() - before };
}

function edited(kind: 'edited' | 'undone', graph: Replay, asof?: string): WorkerResponse {
  const deaths = graph.deaths;
  const dates = new Map(graph.family.facts.people.map(({ id, died_to }) => [id, died_to]));
  const latest = deaths.flatMap(({ person, settled }) => settled ? dates.get(person) ?? [] : []).sort().at(-1);
  return {
    kind, facts: graph.family.facts, deaths, unsettled: graph.unsettled,
    snapshot: snapshot(graph, asof ?? latest ?? originalHoldingsDate),
  };
}

// One answer to a stopped death's question: the page's own edit (Replay.editSettle) on a copy, read
// and freed. The family's graph is left as it was. A refused edit is that answer's refusal, in the
// engine's own words.
function bothWaysBranch(graph: Replay, person: string, { answer, change }: BothWaysQuestion['answers'][number],
  asof: string): BothWaysBranch {
  let next: Replay;
  try {
    next = graph.editSettle([change]);
  } catch (error) {
    const refused = error instanceof ReplayRefusal ? reportFailure(error, true) : undefined;
    if (refused?.kind !== 'refused') throw error;
    return { answer, change, refused };
  }
  try {
    const death = next.deaths.find((entry) => entry.person === person);
    const { rows, unclear } = next.holdings(asof);
    const statutes: Record<string, { cite: string; url: string }> = {};
    for (const { quote_id } of death?.settled ? death.shares : []) {
      const found = ruleQuote(death!.era!, quote_id);
      if (!found) throw new Error(`The rule book has no quote ${death!.era}/${quote_id}.`);
      statutes[quote_id] = { cite: found.statute.cite, url: found.statute.url };
    }
    return { answer, change, deaths: next.deaths, rows, unclear, statutes,
      leftOut: death?.settled ? readLeftOut(next['db'], person) : [] };
  } finally {
    next.close();
  }
}

function bothWays(graph: Replay, person: string, asof: string): BothWays | null {
  const death = graph.deaths.find((entry) => entry.person === person);
  const asked = death ? bothWaysQuestion(graph['db'], death) : undefined;
  if (!asked) return null;
  return { question: asked.question, about: asked.about,
    branches: asked.answers.map((answer) => bothWaysBranch(graph, person, answer, asof)) };
}

type Plan = { operator: string; details: string; children: Plan[] };
type QueryResult = {
  error: string | null;
  columns: string[];
  rows: Record<string, unknown>[];
  plan?: { schema: string; profiled: boolean; root: Plan } | null;
};

function procedureCalls(plan: Plan): string[] {
  const children = plan.children.flatMap(procedureCalls);
  return plan.operator === 'ProcedureCall' ? [plan.details, ...children] : children;
}

function askGraph(db: Pick<RelateDb, 'execute'>, { statement, parameters }: Extract<AskRequest, { kind: 'ask' }>): AskResponse {
  const refused: AskResponse = { kind: 'ask_error', code: 'read_only', message: 'This box is read-only.' };
  // A path with no upper bound can run until the engine stops, so it never reaches Relate.
  if (unboundedPath(statement)) return { kind: 'ask_error', code: 'unbounded_path', message: unboundedPathMessage };
  const bindings = JSON.stringify(parameters);
  const execute = (text: string) => parseExactJson(db.execute(text, bindings)) as QueryResult;

  // WASM can open an empty read-only store, but cannot load this in-memory graph into it.
  // First plan one statement. Relate then checks it inside EXISTS, where its parser
  // refuses writes and LOAD CSV, including clauses omitted from the displayed plan.
  const planned = execute(`EXPLAIN\n${statement}`);
  if (planned.error) return planned.error.includes('writes are not allowed in subquery expressions')
    ? refused : { kind: 'ask_error', code: 'query_error', message: planned.error };
  if (planned.plan?.schema !== 'relate.plan/v1' || planned.plan.profiled !== false) return refused;
  const checked = execute(`EXPLAIN RETURN EXISTS {\n${statement}\n} AS read_only`);
  if (checked.error || checked.plan?.schema !== 'relate.plan/v1' || checked.plan.profiled !== false) return refused;

  // Some DBMS procedures change session state despite passing EXISTS. Procedure calls
  // must be present in the plan so we can check their mode. The version call is safe.
  const callTokens = /\/\/[^\r\n]*|\/\*[\s\S]*?\*\/|'(?:\\[\s\S]|[^'\\])*'|"(?:\\[\s\S]|[^"\\])*"|`(?:``|[^`])*`|(\bCALL\b)(?!\s*[{(])/gi;
  const calls = procedureCalls(planned.plan.root);
  if (calls.length !== Array.from(statement.matchAll(callTokens)).filter(([, call]) => call).length) return refused;
  const otherCalls = calls.filter((call) => call.toLowerCase() !== 'dbms.components()');
  if (otherCalls.length) {
    const modes = execute("SHOW PROCEDURES YIELD name, mode WHERE mode = 'READ' RETURN name");
    const allowed = new Set(modes.rows.map(({ name }) => `${name}()`.toLowerCase()));
    if (modes.error || otherCalls.some((call) => !allowed.has(call.toLowerCase()))) return refused;
  }

  const { columns, rows, error } = execute(statement);
  if (error) return { kind: 'ask_error', code: 'query_error', message: error };
  const shown = rows.slice(0, 100);
  return { kind: 'ask_result', columns, rows: shown, cut: rows.length - shown.length };
}

async function respond(data: WorkerRequest): Promise<WorkerResponse> {
  startup ??= start(data.kind === 'init' ? data.wasm : undefined).catch(reportFailure);
  const ready = await startup;
  if (ready.kind !== 'ready' || data.kind === 'init') return ready;
  if (fatal) return { kind: 'fatal', message: 'The engine stopped. Reload to start it again.' };

  if (data.kind === 'state_worksheet') {
    try {
      return { kind: 'state_worksheet', worksheet: readStateWorksheet(data.family, data.asof) };
    } catch (error) {
      if (!(error instanceof ReplayRefusal)) throw error;
      return { kind: 'state_read_refused', codes: error.codes, messages: error.messages };
    }
  }

  if (data.kind === 'own_begin' || data.kind === 'own_discard' || data.kind === 'own_clear') {
    ownDraft?.close();
    ownDraft = undefined;
    if (data.kind === 'own_clear') {
      own?.close();
      own = undefined;
    }
    if (data.kind !== 'own_begin') return { kind: 'own_cleared' };
    ownDraft = new OwnFamily();
    return { kind: 'own_started', sha256: rulesExportSha, electionEras: ownDraft.electionEras() };
  }
  if (data.kind === 'own_view') {
    const graph = data.commit ? ownDraft : own;
    if (!graph?.deaths.some(({ settled }) => settled)) throw new Error('Settle a family before reading its shares.');
    const read = snapshot(graph, data.asof);
    // Reading the replacement can still fail after settlement. Keep the old graph until this succeeds.
    if (data.commit) {
      own?.close();
      own = graph;
      ownDraft = undefined;
    }
    // A later death that settle_all stopped at is reported unsettled, as a court family's refused death is.
    const deaths = [...graph.deaths, ...graph.stopped];
    // The quotes the stopped death's laws cite, as a court export's refusal_quotes.
    return { kind: 'own_view', facts: graph.facts, deaths, refusal_quotes: readRefusalQuotes(graph['db'], deaths),
      snapshot: read, sha256: rulesExportSha };
  }
  if (data.kind === 'own_call') {
    if (!ownDraft) throw new Error('Start a family before entering facts.');
    const outcome = ownDraft.call(data.step, data.eligible);
    const codes = 'refused' in outcome ? [outcome.refused] : 'refused_codes' in outcome ? outcome.refused_codes : [];
    const about = 'refused_about' in outcome ? outcome.refused_about ?? [] : [];
    const laws = 'refused_laws' in outcome ? outcome.refused_laws ?? [] : [];
    const refusal = codes.length
      ? reportFailure(new ReplayRefusal('death' in outcome ? outcome.death : null, codes, about, undefined, laws)) : undefined;
    return { kind: 'own_step', outcome, ...(refusal?.kind === 'refused' ? { refusal } : {}) };
  }
  if (data.kind === 'hood') {
    if (data.privateFamily) {
      if (!own) throw new Error('Open a private family before reading its graph.');
      const db = own['db'];
      return readHood(db, own.facts.tracts, data.asof, query(db, 'store_constraints').length);
    }
    if (!current || courtConstraints === undefined) throw new Error('Replay a family before reading its graph.');
    return readHood(current['db'], current.family.facts.tracts, data.asof, courtConstraints);
  }

  if (data.kind === 'left_out') {
    const db = data.privateFamily ? own?.['db'] : current?.['db'];
    if (!db) throw new Error('Replay a family before reading who took nothing.');
    return { kind: 'left_out', persons: Object.fromEntries(data.persons.map((person) => [person, readLeftOut(db, person)])) };
  }

  if (data.kind === 'load_family') {
    candidate = undefined;
    const family = parseExport(data.export);
    await checkRuleBook(family.rules_sha256);
    candidate = family;
    return { kind: 'loaded', familyId: family.family_id };
  }
  if (data.kind === 'replay') {
    if (!candidate && current) return { kind: 'replayed', deaths: current.deaths };
    const family = candidate;
    if (!family) throw new Error('Load a family before replaying it.');
    candidate = undefined;
    const prior = current?.family.family_id === family.family_id ? current.deaths : [];
    const mustSettle = new Set(prior.filter(({ settled }) => settled).map(({ person }) => person));
    // Recorded replays use a plain database. Measure the applied ontology separately.
    courtConstraints ??= readCourtConstraints();
    const next = new Replay(family, mustSettle);
    current?.close();
    undo?.close();
    undo = undefined;
    current = next;
    currentEdited = false;
    undoEdited = false;
    return { kind: 'replayed', deaths: next.deaths };
  }
  if (data.kind === 'rule_eras') return { kind: 'rule_eras', eras: ruleEraChoices() };
  if (data.kind === 'search_law') {
    lawStore ??= openLawStore();
    const { sent, found } = searchQuotes(lawStore, data.text);
    // The second step: each line found, on the family the page holds, when it holds one. The reply
    // names that family as it is now, edited or not, so the page labels the walk with the graph it read.
    const walked = data.asof && current ? current : undefined;
    const walks = walked ? walkLines(walked['db'], found.map(({ era, quote }) => ({ era, quote })), data.asof!,
      new Map(walked.family.facts.tracts.map(({ id, name }) => [id, name]))) : [];
    const family = walked ? { title: walked.family.title, edited: currentEdited } : undefined;
    return { kind: 'law_found', text: data.text, sent, ...(family ? { family } : {}), found: found.map(({ quote, era, cite, source }, i) => {
      // The page shows the rule book's copy of the quote the store matched, so they must agree.
      const match = ruleQuote(era, quote);
      if (match?.statute.cite !== cite || match.statute.url !== source) throw new Error(`The rule book has no quote ${era}/${quote} as stored.`);
      return walks.length ? { ...match, walk: walks[i] } : match;
    }) };
  }
  if (data.kind === 'ask_preset') {
    // An unknown name is a query error, never a fatal one: the engine keeps working.
    const name = /^((?:questions\/)?[\w-]+)\.cypher$/.exec(data.file)?.[1];
    const statement = name && loadedCypherFiles().includes(data.file) ? loadCypher(name) : undefined;
    return statement === undefined
      ? { kind: 'ask_error', code: 'query_error', message: `Unknown Cypher file: ${data.file}` }
      : { kind: 'ask_preset', file: data.file, statement };
  }
  if (data.kind === 'what_if' || data.kind === 'what_if_era') {
    const graph = data.privateFamily ? own : current;
    if (!graph) throw new Error(data.privateFamily ? 'Open a private family before asking what if.'
      : 'Replay a family before reading its holdings.');
    const before = graphSize(graph);
    const was = snapshot(graph, data.asof);
    let next: Replay | OwnFamily;
    try {
      next = data.kind === 'what_if_era' ? graph.whatIfEra(data.person, data.era)
        : graph.whatIf({ kind: 'move_dates', id: data.person, died: data.died,
          ...(data.alive_on ? { alive_on: data.alive_on } : {}) });
    } catch (error) {
      // A what-if that stops says why in the port's own words for this family and law.
      if (error instanceof ReplayRefusal) return reportFailure(error, true);
      throw error;
    }
    try {
      const deaths = next instanceof OwnFamily ? [...next.deaths, ...next.stopped] : next.deaths;
      return {
        kind: 'what_if', person: data.person, before: was, after: snapshot(next, data.asof),
        death: deaths.find(({ person }) => person === data.person),
        // With each code's law, where the what-if worked the death out and one rule decides it. A court
        // family's store holds only the quotes its shares cite, so its export's rows come first.
        stopped: whatIfStopped(next instanceof OwnFamily ? next['db'] : next['db'], deaths,
          graph instanceof Replay ? [...graph.family.refusal_quotes ?? [], ...graph.family.quotes] : []),
        graph: { before, during: graphSize(next), after: graphSize(graph) },
      };
    } finally {
      next.close();
    }
  }
  if (!current) throw new Error('Replay a family before reading its holdings.');
  if (data.kind === 'ask') return askGraph(current['db'], data);
  if (data.kind === 'both_ways') return { kind: 'both_ways', person: data.person, asof: data.asof, ways: bothWays(current, data.person, data.asof) };
  if (data.kind === 'edit') {
    const next = data.settle === false ? current.edit(data.changes) : current.editSettle(data.changes);
    let result: WorkerResponse;
    try {
      result = edited('edited', next, data.asof);
    } catch (error) {
      if (!isWasmTrap(error)) next.close();
      throw error;
    }
    undo?.close();
    undo = current;
    current = next;
    undoEdited = currentEdited;
    currentEdited = true;
    return result;
  }
  if (data.kind === 'undo') {
    if (!undo) throw new Error('There is no edit to undo.');
    const result = edited('undone', undo, data.asof);
    current.close();
    current = undo;
    undo = undefined;
    currentEdited = undoEdited;
    undoEdited = false;
    return result;
  }
  if (data.kind === 'holdings') return snapshot(current, data.asof);
  if (data.kind === 'one_hop') {
    const before = performance.now();
    return { kind: 'one_hop', asof: data.asof, ...current.oneHop(data.asof), queryMs: performance.now() - before };
  }
  throw new Error('Unknown worker request.');
}

worker.onmessage = async ({ data }: MessageEvent<WorkerRequest>) => {
  try {
    worker.postMessage(await respond(data));
  } catch (error) {
    if (isWasmTrap(error)) fatal = true;
    worker.postMessage(reportFailure(error));
  }
};

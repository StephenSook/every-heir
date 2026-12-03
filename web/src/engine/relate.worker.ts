import init from '@relate/relate-wasm';
import wasmUrl from '@relate/relate-wasm/relate_bg.wasm?url';
import { isWasmTrap } from '@relate/relate-wasm/trap.js';
import type { FamilyExport } from './export-types';
import { originalHoldingsDate, type Snapshot, type WorkerRequest, type WorkerResponse } from './protocol';
import { loadCypher } from './queries';
import { Replay } from './replay';
import { query, ReplayRefusal } from './graph';
import { readHood } from './hood';
import { OwnFamily } from './own-family';
import { openRulesStore, rulesExportSha } from './rules-store';
import { childEligibility } from './child-eligibility';
import { checkRuleBook } from './rule-book';
import { parseExport } from './verify';
import { readRelateVersion } from './version';
import refusalText from '../../../docs/refusals.json';

const worker = self as unknown as DedicatedWorkerGlobalScope;
const wordingByCode = new Map(refusalText.refusals.map(({ code, reason, fix }) => [code, { code, reason, fix }]));
const { code, reason, fix } = childEligibility;
if (!wordingByCode.has(code)) wordingByCode.set(code, { code, reason, fix });

async function start(wasm?: ArrayBuffer): Promise<WorkerResponse> {
  const before = performance.now();
  const wasmBytes = wasm?.byteLength;
  const url = new URL(wasmUrl, import.meta.url);
  await init({ module_or_path: wasm ?? url });
  const initMs = performance.now() - before;
  return { kind: 'ready', version: readRelateVersion(loadCypher('engine_version')), initMs,
    ...(wasmBytes === undefined ? {} : { wasmBytes }) };
}

function reportFailure(error: unknown): WorkerResponse {
  if (isWasmTrap(error)) {
    return { kind: 'fatal', message: 'The engine stopped. Reload to start it again.' };
  }
  const message = error instanceof Error ? error.message : String(error);
  const codes = error instanceof ReplayRefusal ? error.codes
    : message.includes('integer out of range') ? ['share_arithmetic_out_of_range'] : [];
  const reasons = codes.flatMap((code) => wordingByCode.get(code) ?? []);
  if (reasons.length && reasons.length === codes.length) {
    const death = error instanceof ReplayRefusal ? error.death : null;
    return { kind: 'refused', ...reasons[0], reasons, detail: { message, death, codes } };
  }
  return { kind: 'fatal', message };
}

let startup: Promise<WorkerResponse> | undefined;
let candidate: FamilyExport | undefined;
let current: Replay | undefined;
let undo: Replay | undefined;
let own: OwnFamily | undefined;
let ownDraft: OwnFamily | undefined;
let courtConstraints: number | undefined;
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

function snapshot(graph: Pick<Replay, 'holdings'>, asof: string): Snapshot {
  const before = performance.now();
  return { kind: 'holdings', asof, ...graph.holdings(asof), queryMs: performance.now() - before };
}

function edited(kind: 'edited' | 'undone', graph: Replay, asof?: string): WorkerResponse {
  const deaths = graph.deaths;
  const dates = new Map(graph.family.facts.people.map(({ id, died_to }) => [id, died_to]));
  const latest = deaths.flatMap(({ person, settled }) => settled ? dates.get(person) ?? [] : []).sort().at(-1);
  return {
    kind, facts: graph.family.facts, deaths,
    unsettled: deaths.filter(({ settled }) => !settled).map(({ person }) => person),
    snapshot: snapshot(graph, asof ?? latest ?? originalHoldingsDate),
  };
}

async function respond(data: WorkerRequest): Promise<WorkerResponse> {
  startup ??= start(data.kind === 'init' ? data.wasm : undefined).catch(reportFailure);
  const ready = await startup;
  if (ready.kind !== 'ready' || data.kind === 'init') return ready;
  if (fatal) return { kind: 'fatal', message: 'The engine stopped. Reload to start it again.' };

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
    return { kind: 'own_view', facts: graph.facts, deaths: graph.deaths, snapshot: read, sha256: rulesExportSha };
  }
  if (data.kind === 'own_call') {
    if (!ownDraft) throw new Error('Start a family before entering facts.');
    const outcome = ownDraft.call(data.step, data.eligible);
    const codes = 'refused' in outcome ? [outcome.refused] : 'refused_codes' in outcome ? outcome.refused_codes : [];
    const refusal = codes.length ? reportFailure(new ReplayRefusal(null, codes)) : undefined;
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
    return { kind: 'replayed', deaths: next.deaths };
  }
  if (!current) throw new Error('Replay a family before reading its holdings.');
  if (data.kind === 'edit') {
    const next = current.edit(data.changes);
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
    return result;
  }
  if (data.kind === 'undo') {
    if (!undo) throw new Error('There is no edit to undo.');
    const result = edited('undone', undo, data.asof);
    current.close();
    current = undo;
    undo = undefined;
    return result;
  }
  if (data.kind === 'holdings') return snapshot(current, data.asof);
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

import init from '@relate/relate-wasm';
import wasmUrl from '@relate/relate-wasm/relate_bg.wasm?url';
import { isWasmTrap } from '@relate/relate-wasm/trap.js';
import type { FamilyExport } from './export-types';
import type { Snapshot, WorkerRequest, WorkerResponse } from './protocol';
import { loadCypher } from './queries';
import { Replay } from './replay';
import { ReplayRefusal } from './graph';
import { checkRuleBook } from './rule-book';
import { parseExport } from './verify';
import { readRelateVersion } from './version';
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
let fatal = false;

function snapshot(graph: Replay, asof: string): Snapshot {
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
    snapshot: snapshot(graph, asof ?? latest ?? '0001-01-01'),
  };
}

async function respond(data: WorkerRequest): Promise<WorkerResponse> {
  startup ??= start(data.kind === 'init' ? data.wasm : undefined).catch(reportFailure);
  const ready = await startup;
  if (ready.kind !== 'ready' || data.kind === 'init') return ready;
  if (fatal) return { kind: 'fatal', message: 'The engine stopped. Reload to start it again.' };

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

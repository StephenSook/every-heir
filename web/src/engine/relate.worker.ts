import init, { RelateDb } from '@relate/relate-wasm';
import wasmUrl from '@relate/relate-wasm/relate_bg.wasm?url';
import { isWasmTrap } from '@relate/relate-wasm/trap.js';
import type { FamilyExport } from './export-types';
import type { WorkerRequest, WorkerResponse } from './protocol';
import { loadCypher } from './queries';
import { parseExactJson } from './rational';
import { Replay, ReplayRefusal } from './replay';
import { parseExport } from './verify';

const worker = self as unknown as DedicatedWorkerGlobalScope;

function readVersion(): string {
  let database: RelateDb | undefined = new RelateDb();
  try {
    const result = parseExactJson(database.execute(loadCypher('engine_version'), null)) as {
      rows: { version?: unknown }[];
      error: string | null;
    };
    if (result.error) throw new Error(result.error);

    // The shared query selects the component named Relate.
    const version = result.rows[0]?.version;
    if (typeof version !== 'string' || !version || result.rows.length !== 1) {
      throw new Error('Relate did not return one engine version.');
    }
    return version;
  } catch (error) {
    if (isWasmTrap(error)) database = undefined;
    throw error;
  } finally {
    database?.free();
  }
}

async function start(): Promise<WorkerResponse> {
  const before = performance.now();
  const url = new URL(wasmUrl, import.meta.url);
  await init({ module_or_path: url });
  const initMs = performance.now() - before;
  return { kind: 'ready', version: readVersion(), initMs };
}

function reportFailure(error: unknown): WorkerResponse {
  if (isWasmTrap(error)) {
    return { kind: 'fatal', message: 'The engine stopped. Reload to start it again.' };
  }
  const message = error instanceof Error ? error.message : String(error);
  if (error instanceof ReplayRefusal) {
    return { kind: 'refused', code: error.codes[0], reason: message, fix: '',
      detail: { message, death: error.death, codes: error.codes } };
  }
  if (message.includes('integer out of range')) {
    return {
      kind: 'refused',
      code: 'share_arithmetic_out_of_range',
      reason: 'The share cannot be written exactly with 64-bit integers.',
      fix: 'Check the family record and the lines of descent.',
      detail: { message },
    };
  }
  return { kind: 'fatal', message };
}

let startup: Promise<WorkerResponse> | undefined;
let candidate: FamilyExport | undefined;
let current: Replay | undefined;
let fatal = false;

async function respond(data: WorkerRequest): Promise<WorkerResponse> {
  startup ??= start().catch(reportFailure);
  const ready = await startup;
  if (ready.kind !== 'ready' || data.kind === 'init') return ready;
  if (fatal) return { kind: 'fatal', message: 'The engine stopped. Reload to start it again.' };

  if (data.kind === 'load_family') {
    candidate = undefined;
    candidate = parseExport(data.export);
    return { kind: 'loaded', familyId: candidate.family_id };
  }
  if (data.kind === 'replay') {
    const family = candidate ?? current?.family;
    if (!family) throw new Error('Load a family before replaying it.');
    candidate = undefined;
    const prior = current?.family.family_id === family.family_id ? current.family : undefined;
    const mustSettle = new Set(prior?.deaths.filter(({ settled }) => settled).map(({ person }) => person));
    let next: Replay;
    try {
      next = new Replay(family, mustSettle);
    } catch (error) {
      if (prior && error instanceof ReplayRefusal) {
        const restored = new Replay(prior);
        current?.close();
        current = restored;
      }
      throw error;
    }
    current?.close();
    current = next;
    return { kind: 'replayed', deaths: family.deaths.map(({ person, settled, codes }) => ({ person, settled, codes })) };
  }
  if (!current) throw new Error('Replay a family before reading its holdings.');
  const before = performance.now();
  const holdings = current.holdings(data.asof);
  return { kind: 'holdings', asof: data.asof, ...holdings, queryMs: performance.now() - before };
}

worker.onmessage = async ({ data }: MessageEvent<WorkerRequest>) => {
  try {
    worker.postMessage(await respond(data));
  } catch (error) {
    if (isWasmTrap(error)) fatal = true;
    worker.postMessage(reportFailure(error));
  }
};

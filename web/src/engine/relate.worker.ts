import init, { RelateDb } from '@relate/relate-wasm';
import wasmUrl from '@relate/relate-wasm/relate_bg.wasm?url';
import { isWasmTrap } from '@relate/relate-wasm/trap.js';
import type { WorkerRequest, WorkerResponse } from './protocol';
import { loadCypher } from './queries';
import { parseExactJson } from './rational';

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
worker.onmessage = async ({ data }: MessageEvent<WorkerRequest>) => {
  if (data.kind !== 'init') return;
  startup ??= start().catch(reportFailure);
  worker.postMessage(await startup);
};

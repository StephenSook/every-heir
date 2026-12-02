import init from '@relate/relate-wasm';
import wasmUrl from '@relate/relate-wasm/relate_bg.wasm?url';
import { isWasmTrap } from '@relate/relate-wasm/trap.js';
import type { FamilyExport } from './export-types';
import type { WorkerRequest, WorkerResponse } from './protocol';
import { loadCypher } from './queries';
import { Replay, ReplayRefusal } from './replay';
import { checkRuleBook } from './rule-book';
import { parseExport } from './verify';
import { readRelateVersion } from './version';
import refusalText from '../../../docs/refusals.json';

const worker = self as unknown as DedicatedWorkerGlobalScope;

async function start(wasm?: ArrayBuffer): Promise<WorkerResponse> {
  const before = performance.now();
  const url = new URL(wasmUrl, import.meta.url);
  await init({ module_or_path: wasm ?? url });
  const initMs = performance.now() - before;
  return { kind: 'ready', version: readRelateVersion(loadCypher('engine_version')), initMs };
}

function reportFailure(error: unknown): WorkerResponse {
  if (isWasmTrap(error)) {
    return { kind: 'fatal', message: 'The engine stopped. Reload to start it again.' };
  }
  const message = error instanceof Error ? error.message : String(error);
  const codes = error instanceof ReplayRefusal ? error.codes
    : message.includes('integer out of range') ? ['share_arithmetic_out_of_range'] : [];
  const wording = refusalText.refusals.find(({ code }) => code === codes[0]);
  if (wording) {
    const { code, reason, fix } = wording;
    const death = error instanceof ReplayRefusal ? error.death : undefined;
    return { kind: 'refused', code, reason, fix, detail: { message, death, codes } };
  }
  return { kind: 'fatal', message };
}

let startup: Promise<WorkerResponse> | undefined;
let candidate: FamilyExport | undefined;
let current: Replay | undefined;
let fatal = false;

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
    return { kind: 'replayed', deaths: next.deaths };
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

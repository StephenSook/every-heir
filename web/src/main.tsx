import { signal } from '@preact/signals';
import { render } from 'preact';
import { connectWorker } from './engine/client';
import type { WorkerResponse } from './engine/protocol';
import { expectedHoldings, holdingsMatch, verifiedAssets } from './engine/verify';
import { startOffline } from './sw';
import { EngineCell, type EngineStatus } from './ui/EngineCell';
import { answerText } from './ui/answer';
import { Land } from './ui/Land';

const cell = document.getElementById('engine-status');
const land = document.getElementById('land');
if (!cell || !land) throw new Error('The page is missing a required region.');
const landRoot = land;

const status = signal<EngineStatus>({ state: 'checking' });
const applyUpdate = signal<(() => void) | undefined>(undefined);

function HeaderStatus() {
  return <EngineCell status={status.value} applyUpdate={applyUpdate.value} />;
}
render(<HeaderStatus />, cell);

const offlineSetup = startOffline((apply) => { applyUpdate.value = apply; });
function setConnection() {
  if (status.value.state === 'verified') status.value = { ...status.value, offline: !navigator.onLine };
}
window.addEventListener('online', setConnection);
window.addEventListener('offline', setConnection);

async function start() {
  let engine: ReturnType<typeof connectWorker> | undefined;
  try {
    const sha = document.querySelector<HTMLMetaElement>('meta[name="every-heir-build"]')?.content ?? '';
    // Start the module load in parallel with asset verification. It cannot open a graph until init.
    engine = connectWorker(new Worker(new URL('./engine/relate.worker.ts', import.meta.url), { type: 'module' }));
    const { family, source, wasm } = await verifiedAssets(document.baseURI, sha);
    const ready = await engine.send({ kind: 'init', wasm });
    if (ready.kind !== 'ready') {
      status.value = { state: 'did-not-start' };
      engine.close();
      return;
    }
    if (ready.version !== family.relate_version) throw new Error('Relate returned a different version.');
    const loaded = await engine.send({ kind: 'load_family', export: source });
    if (loaded.kind !== 'loaded' || loaded.familyId !== family.family_id) throw new Error('Family did not load.');
    const replay = await engine.send({ kind: 'replay' });
    if (replay.kind !== 'replayed') throw new Error('The family did not replay.');
    let latest: Extract<WorkerResponse, { kind: 'holdings' }> | undefined;
    for (const asof of Object.keys(family.expected).sort()) {
      const result = await engine.send({ kind: 'holdings', asof });
      if (result.kind !== 'holdings' || result.asof !== asof || !holdingsMatch(result.rows, expectedHoldings(family, asof))) {
        throw new Error(`Holdings did not match the export for ${asof}.`);
      }
      latest = result;
    }
    if (!latest || landRoot.querySelector('h1')?.textContent !== answerText(latest.rows)) {
      throw new Error('The built headline did not match replay.');
    }
    // Load the disclosure font before announcing a quiet, verified tab.
    await Promise.all([offlineSetup, document.fonts.load('600 16px Phudu')]);
    const client = engine;
    let pending: Promise<unknown> = Promise.resolve();
    const send: typeof client.send = (request) => {
      const reply = pending.then(() => client.send(request));
      pending = reply.catch(() => undefined);
      return reply;
    };
    const showVerified = ({ queryMs }: { queryMs: number }) => {
      status.value = { state: 'verified', version: ready.version, queryMs, offline: !navigator.onLine };
    };
    landRoot.replaceChildren();
    render(<Land family={family} initial={latest} send={send}
      onRead={showVerified} onError={() => { status.value = { state: 'did-not-verify' }; }} />, landRoot);
    showVerified(latest);
  } catch {
    engine?.close();
    status.value = { state: 'did-not-verify' };
  }
}

void start();

import { signal } from '@preact/signals';
import { render } from 'preact';
import type { WorkerRequest, WorkerResponse } from './engine/protocol';
import { startOffline } from './sw';

const cell = document.getElementById('engine-status');
if (!cell) throw new Error('The page has no engine status cell.');

const status = signal('Starting Relate');
const applyUpdate = signal<(() => void) | undefined>(undefined);
render(<EngineStatus />, cell);

function EngineStatus() {
  const apply = applyUpdate.value;
  return <>{status}{apply && <button type="button" onClick={apply}>Update ready</button>}</>;
}

const offlineSetup = startOffline((apply) => { applyUpdate.value = apply; });

try {
  const worker = new Worker(new URL('./engine/relate.worker.ts', import.meta.url), { type: 'module' });
  worker.onmessage = async ({ data }: MessageEvent<WorkerResponse>) => {
    if (data.kind === 'ready') {
      await offlineSetup;
      const showReady = () => {
        status.value = `Relate ${data.version} ready${navigator.onLine ? '' : ' · Offline'}`;
      };
      showReady();
      window.addEventListener('online', showReady);
      window.addEventListener('offline', showReady);
    } else if (data.kind === 'refused') status.value = data.reason;
    else if (data.kind === 'fatal') status.value = 'Engine did not start';
  };
  worker.onerror = () => { status.value = 'Engine did not start'; };
  worker.postMessage({ kind: 'init' } satisfies WorkerRequest);
} catch {
  status.value = 'Engine did not start';
}

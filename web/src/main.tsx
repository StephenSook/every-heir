import { signal } from '@preact/signals';
import { render } from 'preact';
import type { WorkerRequest, WorkerResponse } from './engine/protocol';

const cell = document.getElementById('engine-status');
if (!cell) throw new Error('The page has no engine status cell.');

const status = signal('Starting Relate');
render(<>{status}</>, cell);

try {
  const worker = new Worker(new URL('./engine/relate.worker.ts', import.meta.url), { type: 'module' });
  worker.onmessage = ({ data }: MessageEvent<WorkerResponse>) => {
    if (data.kind === 'ready') status.value = `Relate ${data.version} ready`;
    else if (data.kind === 'refused') status.value = data.reason;
    else status.value = 'Engine did not start';
  };
  worker.onerror = () => { status.value = 'Engine did not start'; };
  worker.postMessage({ kind: 'init' } satisfies WorkerRequest);
} catch {
  status.value = 'Engine did not start';
}

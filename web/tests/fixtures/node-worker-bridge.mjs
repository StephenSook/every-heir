// Test fixture: adapt the browser worker's port and WASM fetch to Node.
import { readFile } from 'node:fs/promises';
import { parentPort, workerData } from 'node:worker_threads';

globalThis.self = globalThis;
globalThis.postMessage = (data) => parentPort.postMessage(data);
globalThis.fetch = async (input) => {
  const url = new URL(input);
  if (url.protocol !== 'file:' || !url.pathname.endsWith('.wasm')) {
    throw new Error('Unexpected request from the worker');
  }
  return new Response(await readFile(url), { headers: { 'Content-Type': 'application/wasm' } });
};

await import(workerData);
parentPort.on('message', (data) => globalThis.onmessage({ data }));

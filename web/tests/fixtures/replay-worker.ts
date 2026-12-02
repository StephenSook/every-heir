// Test fixture: run the production worker bundle through Node's worker threads.
import { mkdtemp, readdir, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';
import { Worker } from 'node:worker_threads';
import { build } from 'vite';

export async function withReplayWorker<Request, Reply>(run: (send: (message: Request) => Promise<Reply>) => Promise<void>) {
  const outDir = await mkdtemp(join(tmpdir(), 'every-heir-replay-'));
  try {
    await build({ logLevel: 'silent', build: { outDir } });
    const assets = join(outDir, 'assets');
    const files = (await readdir(assets)).filter((name) => /^relate\.worker-.+\.js$/.test(name));
    if (files.length !== 1) throw new Error('The production build must contain one Relate worker.');
    const bridge = new URL('./node-worker-bridge.mjs', import.meta.url);
    const worker = new Worker(bridge, { workerData: pathToFileURL(join(assets, files[0])).href });
    try {
      await run((message) => new Promise<Reply>((resolve, reject) => {
        const timeout = setTimeout(() => finish(reject, new Error('No reply from Relate worker')), 5000);
        const onMessage = (reply: Reply) => finish(resolve, reply);
        const onError = (error: Error) => finish(reject, error);
        function finish<T>(callback: (value: T) => void, value: T) {
          clearTimeout(timeout);
          worker.off('message', onMessage);
          worker.off('error', onError);
          callback(value);
        }
        worker.once('message', onMessage);
        worker.once('error', onError);
        worker.postMessage(message);
      }));
    } finally {
      await worker.terminate();
    }
  } finally {
    await rm(outDir, { recursive: true, force: true });
  }
}

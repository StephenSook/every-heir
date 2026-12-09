import { mkdtemp, readFile, readdir, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';
import { Worker } from 'node:worker_threads';
import init, { RelateDb } from '@relate/relate-wasm';
import { build } from 'vite';
import { afterAll, expect, test } from 'vitest';
import { workedStateExample } from '../ui/worked-state-example';
import type { WorkerRequest } from './protocol';
import { loadCypher } from './queries';

const outputs: string[] = [];

async function buildWorker(queryOverride?: string) {
  const outDir = await mkdtemp(join(tmpdir(), 'every-heir-worker-'));
  outputs.push(outDir);
  await build({
    logLevel: 'silent',
    build: { outDir },
    worker: {
      plugins: () => [{
        name: 'test-fixture-engine-query',
        enforce: 'post',
        transform(_source, id) {
          if (queryOverride && id.endsWith('/engine_version.cypher?raw')) {
            return `export default ${JSON.stringify(queryOverride)};`;
          }
        },
      }],
    },
  });
  const assets = join(outDir, 'assets');
  const files = await readdir(assets).catch((error: NodeJS.ErrnoException) => {
    if (error.code !== 'ENOENT') throw error;
    return [];
  });
  const [file, ...others] = files.filter((name) => /^relate\.worker-.+\.js$/.test(name));
  expect(file, 'The production build must contain the Relate worker').toBeDefined();
  expect(others).toEqual([]);
  return pathToFileURL(join(assets, file)).href;
}

async function bootWorker(bundle: string, request: WorkerRequest = { kind: 'init' }) {
  const bridge = new URL('../../tests/fixtures/node-worker-bridge.mjs', import.meta.url);
  const worker = new Worker(bridge, { workerData: bundle });
  try {
    return await new Promise<unknown>((resolve, reject) => {
      const timeout = setTimeout(() => reject(new Error('No reply from Relate worker')), 5000);
      worker.once('message', (reply) => { clearTimeout(timeout); resolve(reply); });
      worker.once('error', (error) => { clearTimeout(timeout); reject(error); });
      worker.postMessage(request);
    });
  } finally {
    await worker.terminate();
  }
}

let production: Promise<string> | undefined;
const bootProduction = async () => bootWorker(await (production ??= buildWorker()));

afterAll(async () => {
  await Promise.all(outputs.map((directory) => rm(directory, { recursive: true, force: true })));
});

test('init_reports_version_from_dbms_components', async () => {
  expect(await bootProduction()).toEqual({
    kind: 'ready',
    version: '1.5.0',
    initMs: expect.any(Number),
  });
}, 15000);

test('version_comes_from_the_shared_engine_query', async () => {
  const wasm = await readFile(new URL(import.meta.resolve('@relate/relate-wasm/relate_bg.wasm')));
  await init({ module_or_path: wasm });
  const database = new RelateDb();
  try {
    const { rows, error } = JSON.parse(database.execute(loadCypher('engine_version'), null)) as {
      rows: { version: string }[];
      error: string | null;
    };
    expect(error).toBeNull();
    expect(rows).toEqual([{ version: expect.any(String) }]);
    expect(await bootProduction()).toMatchObject({ kind: 'ready', version: rows[0].version });
  } finally {
    database.free();
  }
}, 15000);

test('integer_out_of_range_becomes_a_named_refusal', async () => {
  // Test fixture: change only the startup query so the pinned WASM emits a real overflow.
  const bundle = await buildWorker('RETURN 9223372036854775807 + 1 AS version');
  expect(await bootWorker(bundle)).toMatchObject({
    kind: 'refused',
    code: 'share_arithmetic_out_of_range',
    reason: expect.any(String),
    fix: expect.any(String),
    detail: { message: expect.stringContaining('integer out of range') },
  });
}, 15000);

test('the production worker returns state shares and statutes in one reply', async () => {
  const { family, asof } = workedStateExample();
  expect(await bootWorker(await (production ??= buildWorker()), { kind: 'state_worksheet', family, asof }))
    .toMatchObject({ kind: 'state_worksheet', worksheet: { asof, tracts: [
      { state: 'GA', owners: [{ owner: 'child', num: 1n, den: 2n }, { owner: 'spouse', num: 1n, den: 2n }] },
      { state: 'FL', owners: [{ owner: 'spouse', num: 1n, den: 1n }],
        paths: [{ lines: [{ steps: [{ statute: { cite: 'Fla. Stat. § 732.102(2)' } }] }] }] },
    ] } });
}, 15000);

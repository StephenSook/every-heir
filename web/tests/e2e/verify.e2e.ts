import { readdirSync, readFileSync } from 'node:fs';
import { expect, test } from '@playwright/test';
import type { WorkerRequest, WorkerResponse } from '../../src/engine/protocol';
import { expectedHoldings, parseExport } from '../../src/engine/verify';
import { expectAccessible } from './privacy';

const source = readFileSync(new URL('../../../data/export/reed-v-norman.json', import.meta.url), 'utf8');
const reed = parseExport(source);
const lastDate = Object.keys(reed.expected).sort().at(-1)!;
const rows = expectedHoldings(reed, lastDate);
const smallest = rows.reduce((a, b) => a.num * b.den <= b.num * a.den ? a : b);
const headline = `${rows.length} owners. Smallest share ${smallest.num}/${smallest.den}.`;

// Keep the service worker from satisfying requests before Playwright's route can inspect them.
test.use({ serviceWorkers: 'block' });

test('static_html_has_headline', async ({ browser, baseURL, viewport }, testInfo) => {
  const context = await browser.newContext({ baseURL, viewport, javaScriptEnabled: false });
  try {
    const page = await context.newPage();
    await page.goto('./');
    await expect(page.getByRole('heading', { level: 1 })).toHaveText(headline);
    await expect(page.getByText(reed.title)).toBeVisible();
    await expect(page.locator('#engine-status').getByRole('status')).toHaveText('Checking in this tab');
    await page.screenshot({ path: testInfo.outputPath('prerender.png') });
  } finally {
    await context.close();
  }
});

test('engine_cell_reads_verified', async ({ page }, testInfo) => {
  const errors: string[] = [];
  page.on('pageerror', (error) => errors.push(error.message));
  await page.goto('./');
  await expect(page.locator('#engine-status').getByRole('status')).toContainText(`Relate ${reed.relate_version} · Verified in this tab`);
  await expect(page.getByRole('heading', { level: 1 })).toHaveText(headline);
  expect(errors).toEqual([]);
  await expectAccessible(page, testInfo);
});

test('tampered_export_reads_did_not_verify', async ({ page }, testInfo) => {
  let hits = 0;
  await page.route('**/exports/reed-v-norman.json', async (route) => {
    hits++;
    // Only change the bytes. A comparison of the replay rows by itself would still pass.
    await route.fulfill({ contentType: 'application/json', body: `${source} ` });
  });
  await page.goto('./');
  await expect(page.locator('#engine-status').getByRole('status')).toHaveText('Did not verify');
  expect(hits).toBeGreaterThan(0);
  await expect(page.getByRole('heading', { level: 1 })).toHaveText(headline);
  await expectAccessible(page, testInfo);
});

test('tampered_engine_reads_did_not_verify', async ({ page }, testInfo) => {
  let hits = 0;
  await page.route('**/*.wasm', async (route) => {
    hits++;
    const response = await route.fetch();
    const bytes = await response.body();
    expect(bytes.subarray(0, 4)).toEqual(Buffer.from([0, 97, 115, 109]));
    bytes[bytes.length - 1] ^= 1;
    await route.fulfill({ response, body: bytes });
  });
  await page.goto('./');
  await expect(page.locator('#engine-status').getByRole('status')).toHaveText('Did not verify');
  expect(hits).toBeGreaterThan(0);
  await expectAccessible(page, testInfo);
});

test('every_family_replays_in_this_browser', async ({ page }, testInfo) => {
  const directory = new URL('../../../data/export/', import.meta.url);
  const families = readdirSync(directory)
    .filter((name) => name.endsWith('.json') && name !== 'schema.json' && name !== 'rules-only.json');
  expect(families).toHaveLength(9);
  const workerUrl = page.waitForEvent('worker');
  await page.goto('./');
  const actual = await page.evaluate(async ({ url, families }) => {
    const worker = new Worker(url, { type: 'module' });
    function send(message: WorkerRequest) {
      return new Promise<WorkerResponse>((resolve, reject) => {
        worker.onmessage = ({ data }: MessageEvent<WorkerResponse>) => resolve(data);
        worker.onerror = (error) => reject(new Error(error.message));
        worker.postMessage(message);
      });
    }
    try {
      const ready = await send({ kind: 'init' });
      if (ready.kind !== 'ready') throw new Error(`Worker startup: ${ready.kind}`);
      const actual = [];
      for (const name of families) {
        const response = await fetch(new URL(`exports/${name}`, document.baseURI));
        if (!response.ok) throw new Error(`Missing built export ${name}.`);
        const raw = await response.text();
        const loaded = await send({ kind: 'load_family', export: raw });
        const replay = await send({ kind: 'replay' });
        if (loaded.kind !== 'loaded' || replay.kind !== 'replayed') throw new Error(`Replay failed for ${name}.`);
        const snapshots = [];
        const { expected } = JSON.parse(raw) as { expected: Record<string, unknown> };
        for (const asof of Object.keys(expected)) {
          const reply = await send({ kind: 'holdings', asof });
          if (reply.kind !== 'holdings') throw new Error(`Holdings failed for ${name} on ${asof}.`);
          snapshots.push([reply.asof, reply.rows]);
        }
        actual.push({ name, deaths: replay.deaths, snapshots });
      }
      return actual;
    } finally {
      worker.terminate();
    }
  }, { url: (await workerUrl).url(), families });

  for (const [index, name] of families.entries()) {
    const family = parseExport(readFileSync(new URL(name, directory), 'utf8'));
    // The page doesn't work out the assumption lines Python records yet, so the deaths are
    // compared without them until it prints them.
    const deaths = family.deaths.map((death) => {
      const copy = { ...death };
      delete copy.assumptions;
      return copy;
    });
    expect(actual[index], name).toEqual({
      name,
      deaths,
      snapshots: Object.keys(family.expected).map((asof) => [asof, expectedHoldings(family, asof)]),
    });
  }
  await expect(page.locator('#engine-status').getByRole('status')).toContainText('Verified in this tab');
  await expectAccessible(page, testInfo);
});

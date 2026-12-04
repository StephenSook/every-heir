import { readFileSync } from 'node:fs';
import { expect, test, type Page } from '@playwright/test';
import type { WorkerResponse } from '../../src/engine/protocol';
import type { BuildReceipt } from '../../src/engine/verify';
import { expectAccessible, expectReady } from './privacy';

const receipt = JSON.parse(readFileSync(new URL('../../dist/build.json', import.meta.url), 'utf8')) as BuildReceipt;
const engineMB = (receipt.engine_wasm.bytes / 1_000_000).toFixed(1);

// Holds the engine's response back, so the test can look at the page while the download runs.
async function holdEngine(page: Page, ms: number) {
  await page.route('**/assets/relate_bg-*.wasm', async (route) => {
    const response = await route.fetch();
    const body = await response.body();
    await new Promise((resolve) => setTimeout(resolve, ms));
    await route.fulfill({ response, body });
  });
}

async function observeLoader(page: Page) {
  await page.addInitScript(() => {
    const replies: WorkerResponse[] = [];
    const steps = new Map<string, { text: string; replies: WorkerResponse[] }>();
    const OriginalWorker = window.Worker;
    window.Worker = class extends OriginalWorker {
      constructor(...args: ConstructorParameters<typeof Worker>) {
        super(...args);
        this.addEventListener('message', ({ data }: MessageEvent<WorkerResponse>) => replies.push(data));
      }
    };
    new MutationObserver(() => {
      for (const step of document.querySelectorAll<HTMLElement>('[data-loader-step]')) {
        const key = step.dataset.loaderStep!;
        if (!steps.has(key)) steps.set(key, { text: step.textContent!.trim(), replies: [...replies] });
      }
    }).observe(document, { subtree: true, childList: true, characterData: true });
    Object.assign(window, { readLoaderTrace: () => [...steps.values()] });
  });
  return () => page.evaluate(() => (window as unknown as {
    readLoaderTrace(): { text: string; replies: WorkerResponse[] }[];
  }).readLoaderTrace());
}

test('steps_are_real_worker_messages', async ({ page }, testInfo) => {
  const readTrace = await observeLoader(page);
  await page.goto('./');
  await expectReady(page);
  await expect(page.locator('[data-honest-loader]')).toHaveCount(0);
  const steps = await readTrace();
  expect(steps).toHaveLength(4);
  // The download step shows before the engine has started: no worker reply exists yet.
  expect(steps[0].replies).toEqual([]);
  const ready = steps[1].replies.find((reply) => reply.kind === 'ready');
  const replay = steps[2].replies.find((reply) => reply.kind === 'replayed');
  const holdings = steps[3].replies.filter((reply) => reply.kind === 'holdings').at(-1);
  expect(ready?.wasmBytes).toBe(receipt.engine_wasm.bytes);
  expect(replay?.deaths.length).toBeGreaterThan(0);
  expect(holdings?.rows.length).toBeGreaterThan(0);
  expect(steps.map(({ text }) => text)).toEqual([
    `Downloading engine 0.0 of ${engineMB} MB`,
    `Engine ${(ready!.wasmBytes! / 1_000_000).toFixed(1)} MB`,
    `Replayed ${replay!.deaths.length} deaths`,
    `Checked ${holdings!.rows.length} shares`,
  ]);
  await expectAccessible(page, testInfo);
});

test('a_slow_engine_download_shows_the_loader_at_once', async ({ page }, testInfo) => {
  await holdEngine(page, 3000);
  await page.goto('./');
  const loader = page.locator('[data-honest-loader]');
  await expect(loader.locator('[data-loader-step="download"]')).toHaveText(`Downloading engine 0.0 of ${engineMB} MB`);
  await expect(page.locator('#engine-status').getByRole('status')).toHaveText('Checking in this tab');
  await expectAccessible(page, testInfo);
  await expectReady(page);
  await expect(loader).toHaveCount(0);
});

test('a_slow_download_shows_without_the_intro_under_reduced_motion', async ({ browser, baseURL }) => {
  const context = await browser.newContext({ baseURL, reducedMotion: 'reduce' });
  try {
    const page = await context.newPage();
    const readTrace = await observeLoader(page);
    await holdEngine(page, 3000);
    await page.goto('./');
    const loader = page.locator('[data-honest-loader]');
    // After a second the download shows, the only step, and it goes when the download ends.
    await expect(loader.locator('[data-loader-step="download"]')).toHaveText(`Downloading engine 0.0 of ${engineMB} MB`);
    await expectReady(page);
    await expect(loader).toHaveCount(0);
    expect((await readTrace()).map(({ text }) => text)).toEqual([`Downloading engine 0.0 of ${engineMB} MB`]);
  } finally {
    await context.close();
  }
});

// A repeat visit or reduced motion skips the intro. The engine download alone can still show, as
// its own notice, when it is still running after a second: a busy machine can take that long even
// with the engine cached, so the test allows that notice and nothing else.
function expectIntroSkipped(steps: { text: string }[]) {
  expect(steps.filter(({ text }) => !text.startsWith('Downloading engine '))).toEqual([]);
}

test('skipped_on_repeat_visit_and_reduced_motion', async ({ page, browser, baseURL }) => {
  const readTrace = await observeLoader(page);
  await page.goto('./');
  await expectReady(page);
  expect(await readTrace()).toHaveLength(4);
  await page.reload();
  await expectReady(page);
  expectIntroSkipped(await readTrace());
  await expect(page.locator('[data-honest-loader]')).toHaveCount(0);

  const context = await browser.newContext({ baseURL, reducedMotion: 'reduce' });
  try {
    const reduced = await context.newPage();
    const trace = await observeLoader(reduced);
    await reduced.goto('./');
    await expectReady(reduced);
    expectIntroSkipped(await trace());
    await expect(reduced.locator('[data-honest-loader]')).toHaveCount(0);
  } finally {
    await context.close();
  }
});

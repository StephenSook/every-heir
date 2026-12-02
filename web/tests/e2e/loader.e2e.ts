import { expect, test, type Page } from '@playwright/test';
import type { WorkerResponse } from '../../src/engine/protocol';
import { expectReady } from './privacy';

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

test('steps_are_real_worker_messages', async ({ page }) => {
  const readTrace = await observeLoader(page);
  await page.goto('./');
  await expectReady(page);
  await expect(page.locator('[data-honest-loader]')).toHaveCount(0);
  const steps = await readTrace();
  expect(steps).toHaveLength(3);
  const ready = steps[0].replies.find((reply) => reply.kind === 'ready');
  const replay = steps[1].replies.find((reply) => reply.kind === 'replayed');
  const holdings = steps[2].replies.filter((reply) => reply.kind === 'holdings').at(-1);
  expect(ready?.wasmBytes).toBeGreaterThan(0);
  expect(replay?.deaths.length).toBeGreaterThan(0);
  expect(holdings?.rows.length).toBeGreaterThan(0);
  expect(steps.map(({ text }) => text)).toEqual([
    `Engine ${(ready!.wasmBytes! / 1_000_000).toFixed(1)} MB`,
    `Replayed ${replay!.deaths.length} deaths`,
    `Checked ${holdings!.rows.length} shares`,
  ]);
});

test('skipped_on_repeat_visit_and_reduced_motion', async ({ page, browser, baseURL }) => {
  const readTrace = await observeLoader(page);
  await page.goto('./');
  await expectReady(page);
  expect(await readTrace()).toHaveLength(3);
  await page.reload();
  await expectReady(page);
  expect(await readTrace()).toHaveLength(0);

  const context = await browser.newContext({ baseURL, reducedMotion: 'reduce' });
  try {
    const reduced = await context.newPage();
    const trace = await observeLoader(reduced);
    await reduced.goto('./');
    await expectReady(reduced);
    expect(await trace()).toHaveLength(0);
    await expect(reduced.locator('[data-honest-loader]')).toHaveCount(0);
  } finally {
    await context.close();
  }
});

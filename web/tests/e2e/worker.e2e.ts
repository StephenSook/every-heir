import { expect, test } from '@playwright/test';
import { expectAccessible, expectReady } from './privacy';

test('worker_reports_the_engine_version', async ({ page }, testInfo) => {
  const errors: string[] = [];
  const workerUrls: string[] = [];
  page.on('pageerror', (error) => errors.push(error.message));
  page.on('worker', (worker) => workerUrls.push(worker.url()));

  await page.goto('./');
  await expectReady(page);
  expect(workerUrls).toContainEqual(expect.stringMatching(/\/assets\/relate\.worker-.+\.js$/));
  expect(errors).toEqual([]);

  await expectAccessible(page, testInfo);
  await page.screenshot({ path: testInfo.outputPath('worker-ready.png') });
});

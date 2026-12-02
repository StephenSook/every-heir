import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';

test('worker_reports_the_engine_version', async ({ page }, testInfo) => {
  const errors: string[] = [];
  const workerUrls: string[] = [];
  page.on('pageerror', (error) => errors.push(error.message));
  page.on('worker', (worker) => workerUrls.push(worker.url()));

  await page.goto('./');
  await expect(page.getByRole('status')).toHaveText('Relate 1.5.0 ready');
  expect(workerUrls).toContainEqual(expect.stringMatching(/\/assets\/relate\.worker-.+\.js$/));
  expect(errors).toEqual([]);

  const results = await new AxeBuilder({ page })
    .withTags(['wcag2a', 'wcag2aa', 'wcag21aa', 'wcag22aa'])
    .analyze();
  expect(results.violations).toEqual([]);
  await page.screenshot({ path: testInfo.outputPath('worker-ready.png') });
});

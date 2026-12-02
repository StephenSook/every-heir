import AxeBuilder from '@axe-core/playwright';
import { expect, type Page, type TestInfo } from '@playwright/test';

export async function expectReady(page: Page) {
  await expect(page.locator('#engine-status').getByRole('status')).toHaveText(/^Relate \d+\.\d+\.\d+ · Verified in this tab · \d+\.\d ms(?: · Offline)?$/);
}

export async function expectAccessible(page: Page, testInfo: TestInfo) {
  const results = await new AxeBuilder({ page })
    .withTags(['wcag2a', 'wcag2aa', 'wcag21aa', 'wcag22aa'])
    .analyze();
  expect(results.violations).toEqual([]);
  await page.screenshot({ path: testInfo.outputPath('app.png') });
}

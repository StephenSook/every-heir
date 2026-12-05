import AxeBuilder from '@axe-core/playwright';
import { expect, type Page, type TestInfo } from '@playwright/test';

export async function expectReady(page: Page) {
  await expect(page.locator('#engine-status').getByRole('status')).toHaveText(/^Relate \d+\.\d+\.\d+ · Verified in this tab · \d+\.\d ms(?: · Offline)?$/);
}

export async function openMenuAction(page: Page, name: string) {
  await page.getByRole('button', { name: 'Menu', exact: true }).click();
  await page.getByRole('dialog', { name: 'Menu', exact: true }).getByRole('button', { name, exact: true }).click();
}

export async function expectAccessible(page: Page, testInfo: TestInfo) {
  const results = await new AxeBuilder({ page })
    .withTags(['wcag2a', 'wcag2aa', 'wcag21aa', 'wcag22aa'])
    .analyze();
  expect(results.violations).toEqual([]);
  await page.screenshot({ path: testInfo.outputPath('app.png') });
}

// axe reads a control that sits partly under the sticky header as too small, so where a check
// would otherwise run with the page scrolled part-way, it runs from the top of the page once the
// page stays there, and reads the page's own layout.
export async function expectAccessibleFromTop(page: Page, testInfo: TestInfo) {
  await page.waitForFunction(() => new Promise((resolve) => {
    window.scrollTo({ top: 0, behavior: 'instant' });
    setTimeout(() => resolve(window.scrollY === 0), 200);
  }));
  await expectAccessible(page, testInfo);
}

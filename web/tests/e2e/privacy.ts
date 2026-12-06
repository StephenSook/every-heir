import AxeBuilder from '@axe-core/playwright';
import { expect, type Page, type TestInfo } from '@playwright/test';

// How long a page load may take to load and check the engine. The first page in a newly launched
// browser can take longer than the 5 s default on a 4-vCPU CI runner: in the sharded CI, the last
// shard starts both workers on Firefox at once, and both first pages still read "Checking in this
// tab" at 5 s, with every file fetched within 1.1 s (run 47495149231). The time is the browsers
// compiling the engine and checking the store, not the network.
export const READY_TIMEOUT = 20_000;

export async function expectReady(page: Page) {
  await expect(page.locator('#engine-status').getByRole('status')).toHaveText(/^Relate \d+\.\d+\.\d+ · Verified in this tab · \d+\.\d ms(?: · Offline)?$/, { timeout: READY_TIMEOUT });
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
  // Label in Name (WCAG 2.5.3): axe marks this rule experimental and skips it unless asked, and
  // Lighthouse flagged it on the owner buttons. A control's spoken name must hold its visible text.
  const labels = await new AxeBuilder({ page })
    .options({ runOnly: { type: 'rule', values: ['label-content-name-mismatch'] }, rules: { 'label-content-name-mismatch': { enabled: true } } })
    .analyze();
  expect(labels.violations).toEqual([]);
  await page.screenshot({ path: testInfo.outputPath('app.png') });
}

// axe reads a control that sits partly under the sticky header as too small, so where a check
// would otherwise run with the page scrolled part-way, it runs from the top of the page once the
// page stays there, and reads the page's own layout. Chromium drops an instant scroll made while a
// smooth scroll runs (the animation's next frame puts the page back part-way down), so this scrolls
// up again until the page is still at the top 200 ms later. page.evaluate awaits the promise;
// waitForFunction would take the promise itself as a pass.
export async function expectAccessibleFromTop(page: Page, testInfo: TestInfo) {
  await expect.poll(() => page.evaluate(() => new Promise<number>((resolve) => {
    window.scrollTo({ top: 0, behavior: 'instant' });
    setTimeout(() => resolve(window.scrollY), 200);
  }))).toBe(0);
  await expectAccessible(page, testInfo);
}

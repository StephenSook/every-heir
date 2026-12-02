import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';
import { expectReady } from './privacy';

test('header_exists_without_js', async ({ browser, baseURL, viewport }) => {
  const context = await browser.newContext({ baseURL, viewport, javaScriptEnabled: false });
  try {
    const page = await context.newPage();
    await page.goto('./');
    const header = page.getByRole('banner');
    await expect(header.getByRole('navigation', { name: 'Main' })).toBeVisible();
    await expect(header.getByRole('link', { name: 'Every Heir' })).toBeVisible();
    await expect(page.getByRole('main').getByRole('heading', { level: 1 })).toBeVisible();
  } finally {
    await context.close();
  }
});

test('axe_clean_on_home', async ({ page }, testInfo) => {
  const errors: string[] = [];
  page.on('pageerror', (error) => errors.push(error.message));
  await page.goto('./');
  await expect(page.getByRole('main')).toBeVisible();

  const results = await new AxeBuilder({ page })
    .withTags(['wcag2a', 'wcag2aa', 'wcag21aa', 'wcag22aa'])
    .analyze();
  expect(results.violations).toEqual([]);

  const widths = await page.evaluate(() => ({
    document: document.documentElement.scrollWidth,
    viewport: document.documentElement.clientWidth,
  }));
  expect(widths.document).toBe(widths.viewport);
  expect(errors).toEqual([]);
  await page.screenshot({ path: testInfo.outputPath('home.png') });
});

test('header_nav_tracks_routes_and_browser_history', async ({ page }) => {
  const current = page.locator('.site-header nav a[aria-current="page"]');
  const routes = [
    ['#/', 'Land'],
    ['#/check', 'Check'],
    ['#/judge', 'Judge'],
    ['#/judge?section=under-the-hood', 'Judge'],
    ['#/worksheet', 'Land'],
    ['#/worksheet?date=today', 'Land'],
    ['#/owner/jc-reed?asof=1920-12-31', 'Land'],
  ] as const;
  await page.goto('./');
  await expectReady(page);
  await expect(current).toHaveText('Land');
  for (const [hash, label] of routes) {
    await page.goto(`./${hash}`);
    await expect(current).toHaveText(label);
  }
  for (const [, label] of routes.slice(0, -1).reverse()) {
    await page.goBack();
    await expect(current).toHaveText(label);
  }
  for (const [, label] of routes.slice(1)) {
    await page.goForward();
    await expect(current).toHaveText(label);
  }
  await expect(current).toHaveCSS('text-decoration-line', 'underline');
});

test('header_nav_marks_a_direct_route_before_engine_verification', async ({ page }) => {
  await page.route('**/build.json', (route) => route.abort());
  await page.goto('./#/check');
  await expect(page.locator('.site-header nav a[aria-current="page"]')).toHaveText('Check');
});

import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';
import { expectAccessible, expectReady } from './privacy';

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

test('axe_clean_on_prerendered_home_without_app_scripts', async ({ browser, baseURL, viewport }, testInfo) => {
  // The page a screen-reader user lands on before the engine starts, as built, on a DOM that
  // nothing rebuilds while axe walks it. axe runs its own script in the page, so a context with
  // JavaScript off cannot run it ("Frame cannot run scripts"); the page's own script files are
  // refused instead, and no service worker answers for them.
  const context = await browser.newContext({ baseURL, viewport, serviceWorkers: 'block' });
  try {
    const page = await context.newPage();
    const refused: string[] = [];
    await page.route(/\.m?js(\?.*)?$/, (route) => {
      refused.push(route.request().url());
      return route.abort();
    });
    await page.goto('./');
    expect(refused.length).toBeGreaterThan(0);
    await expect(page.locator('#land[data-prerendered]')).toHaveCount(1);
    await expect(page.getByRole('main').getByRole('heading', { level: 1 })).toBeVisible();
    const results = await new AxeBuilder({ page })
      .withTags(['wcag2a', 'wcag2aa', 'wcag21aa', 'wcag22aa'])
      .analyze();
    expect(results.violations).toEqual([]);
    await page.screenshot({ path: testInfo.outputPath('home-no-js.png') });
  } finally {
    await context.close();
  }
});

test('axe_clean_on_home', async ({ page }, testInfo) => {
  const errors: string[] = [];
  page.on('pageerror', (error) => errors.push(error.message));
  await page.goto('./');
  // Wait until the engine has verified: axe started while the prerendered land is being replaced
  // could hang Playwright's Firefox (1 of 10 runs in a probe; 0 of 60 once ready).
  await expectReady(page);

  const widths = await page.evaluate(() => ({
    document: document.documentElement.scrollWidth,
    viewport: document.documentElement.clientWidth,
  }));
  expect(widths.document).toBe(widths.viewport);
  expect(errors).toEqual([]);
  await expectAccessible(page, testInfo);
  await page.screenshot({ path: testInfo.outputPath('home.png') });
});

test('header_nav_tracks_routes_and_browser_history', async ({ page }) => {
  const current = page.locator('.site-header nav a[aria-current="page"]');
  const routes = [
    ['#/', 'Land'],
    ['#/check', 'Check'],
    ['#/judge', 'For judges'],
    ['#/judge?section=under-the-hood', 'For judges'],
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

// Two address changes set in one step end on the last one: the router reads the address when it
// handles each change, so nothing in between can win. Once across views, once across dates.
test('two_address_changes_in_one_step_end_on_the_last', async ({ page }) => {
  const main = page.getByRole('main');
  const current = page.locator('.site-header nav a[aria-current="page"]');
  await page.goto('./');
  await expectReady(page);
  await page.evaluate(() => { location.hash = '#/check'; location.hash = '#/judge'; });
  await expect(main.getByRole('heading', { level: 1 })).toHaveText('For judges');
  await expect(current).toHaveText('For judges');

  await page.goto('./#/');
  await expectReady(page);
  const slider = main.getByRole('slider', { name: 'Year' });
  await expect(slider).toHaveValue('1920');
  await page.evaluate(() => { location.hash = '#/?asof=1921-06-01'; location.hash = '#/?asof=1919-12-31'; });
  await expect(slider).toHaveValue('1919');
  await expect(current).toHaveText('Land');
});

// The source is one click from every page on a desktop. A phone's header keeps only the brand, the
// status and the menu, as it hides the route links; For judges links the repository there.
test('the header links the repository on GitHub', async ({ page, viewport }) => {
  await page.goto('./');
  await expectReady(page);
  const link = page.getByRole('banner').getByRole('link', { name: 'Source on GitHub', exact: true, includeHidden: true });
  await expect(link).toHaveCount(1);
  await expect(link).toHaveText('GitHub');
  await expect(link).toHaveAttribute('href', 'https://github.com/StephenSook/every-heir');
  await expect(link).toHaveAttribute('target', '_blank');
  await expect(link).toHaveAttribute('rel', 'noopener noreferrer');
  await expect(link).not.toHaveAttribute('aria-current', /.*/);
  if ((viewport?.width ?? 0) < 900) {
    await expect(link).toBeHidden();
    return;
  }
  await expect(link).toBeVisible();
  // Styled as the route links beside it, and the header stays one row.
  const forJudges = page.getByRole('banner').getByRole('link', { name: 'For judges', exact: true });
  await expect(link).toHaveCSS('font-family', await forJudges.evaluate((element) => getComputedStyle(element).fontFamily));
  const [linkBox, judgesBox] = [(await link.boundingBox())!, (await forJudges.boundingBox())!];
  expect(linkBox.y).toBe(judgesBox.y);
  expect(linkBox.height).toBe(judgesBox.height);
  // The links don't follow the route: the page itself stays on the land.
  await page.goto('./#/judge');
  await expect(link).not.toHaveAttribute('aria-current', /.*/);
});

// Each route names its own tab, the land by the court family on it.
test('each route names its tab', async ({ page }) => {
  await page.goto('./');
  await expectReady(page);
  await expect(page).toHaveTitle('Reed v. Norman (Ga. 1924) · Every Heir');
  const routes = [
    ['#/check', 'Court check · Every Heir'],
    ['#/judge', 'For judges · Every Heir'],
    ['#/judge?section=under-the-hood', 'For judges · Every Heir'],
    ['#/worksheet', 'Worksheet · Every Heir'],
    ['#/owner/jc-reed?asof=1920-12-31', 'Reed v. Norman (Ga. 1924) · Every Heir'],
    ['#/?family=roach-v-roach', 'Roach v. Roach (Ga. 2009) · Every Heir'],
    ['#/check', 'Court check · Every Heir'],
  ] as const;
  for (const [hash, title] of routes) {
    await page.evaluate((next) => { location.hash = next; }, hash);
    await expect(page).toHaveTitle(title);
  }
  await page.goBack();
  await expect(page).toHaveTitle('Roach v. Roach (Ga. 2009) · Every Heir');
  // The family form on the land is named for itself, and the land again once it closes.
  await page.evaluate(() => { location.hash = '#/'; });
  await expectReady(page);
  await expect(page).toHaveTitle('Reed v. Norman (Ga. 1924) · Every Heir');
  await page.getByRole('button', { name: 'Start your own family', exact: true }).click();
  await expect(page).toHaveTitle('Start your own family · Every Heir');
  await page.getByRole('button', { name: 'Back to court family', exact: true }).click();
  await expect(page).toHaveTitle('Reed v. Norman (Ga. 1924) · Every Heir');
});

// Before the engine has verified, the route still names the tab.
test('a direct route names its tab before the engine verifies', async ({ page }) => {
  await page.route('**/build.json', (route) => route.abort());
  await page.goto('./#/judge');
  await expect(page).toHaveTitle('For judges · Every Heir');
});

test('header_nav_marks_a_direct_route_before_engine_verification', async ({ page }) => {
  await page.route('**/build.json', (route) => route.abort());
  await page.goto('./#/check');
  await expect(page.locator('.site-header nav a[aria-current="page"]')).toHaveText('Check');
});

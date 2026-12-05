import { readFileSync } from 'node:fs';
import { expect, test, type Locator, type Page, type Request } from '@playwright/test';
import { addChild, landRows } from './edit-fixture';
import { fillOwnFamily } from './own-family-fixture';
import { expectAccessibleFromTop, expectReady } from './privacy';

type SourcePage = { rule: string; quote: string; url: string; printed_page?: string | number };

const { statutes } = JSON.parse(readFileSync(new URL('../../../sources/pages.json', import.meta.url), 'utf8')) as {
  statutes: SourcePage[];
};
const sourceLabel = /^(See it on page .+|See the source page)$/;

async function goToReed(page: Page) {
  await page.goto('./#/?asof=1920-12-31');
  await expectReady(page);
  await expect(page.locator('[data-holdings-asof="1920-12-31"]')).toBeVisible();
}

async function openReedPath(page: Page) {
  await page.locator('.land-owners [data-owner="jc-reed"] button').click();
  const panel = page.getByRole('dialog', { name: 'J. C. Reed', exact: true });
  await expect(panel).toBeVisible();
  return panel;
}

async function expectSourceLinks(region: Locator) {
  const quotes = region.locator('.statute-quote');
  await expect(quotes).toHaveCount(3);
  await expect(region.getByRole('link', { name: sourceLabel })).toHaveCount(3);
  for (const quote of await quotes.all()) {
    const reading = quote.locator('[data-quote-key]');
    const rule = await reading.getAttribute('data-quote-rule');
    const key = await reading.getAttribute('data-quote-key');
    const row = statutes.find((row) => row.rule === rule && `${row.rule}/${row.quote}` === key);
    if (!row) throw new Error(`No source page for ${key} (rule ${rule}).`);
    const link = quote.getByRole('link', { name: sourceLabel });
    await expect(link).toHaveText(row.printed_page == null ? 'See the source page' : `See it on page ${row.printed_page}`);
    await expect(link).toHaveAttribute('href', row.url);
    await expect(link).toHaveAttribute('rel', 'noopener noreferrer');
    await expect(link).toHaveAttribute('target', '_blank');
    // A dot sits between the citation and the source-page link, and the two links have different names.
    await expect(quote.locator('[data-source-separator]')).toHaveText('\u00b7');
    const names = await quote.getByRole('link').evaluateAll((links) => links.map((a) => a.textContent?.trim()));
    expect(names).toHaveLength(2);
    expect(new Set(names).size).toBe(2);
    expect(await quote.evaluate((element) => element.textContent?.replace(/\s+/g, ' ')))
      .toContain(`${names[0]} \u00b7 ${names[1]}`);
  }
}

async function expectPlainQuotes(region: Locator, count: number) {
  const readings = region.locator('[data-quote-key]');
  await expect(readings).toHaveCount(count);
  for (const reading of await readings.all()) {
    await expect(reading).toBeVisible();
    await expect(reading).toHaveText(/\S/);
  }
  await expect(region.getByRole('link', { name: sourceLabel })).toHaveCount(0);
}

test.describe('source-page fetch', () => {
  // Observe the page's own GET directly.
  test.use({ serviceWorkers: 'block' });

  test('requests source pages on open and reuses them in the worksheet', async ({ context, page }, testInfo) => {
    const requests: Request[] = [];
    context.on('request', (request) => requests.push(request));
    await goToReed(page);
    const atReady = requests.length;
    const asset = await page.evaluate(() => new URL('source-pages.json', document.baseURI).href);
    expect(requests.filter((request) => request.url() === asset)).toHaveLength(0);

    await expectSourceLinks(await openReedPath(page));
    await page.goto('./#/worksheet?asof=1920-12-31');
    const worksheet = page.locator('[data-worksheet-owner="jc-reed"]');
    await expectSourceLinks(worksheet);

    await context.setOffline(true);
    await expectPlainQuotes(worksheet, 3);
    await context.setOffline(false);
    await expectSourceLinks(worksheet);

    const afterReady = requests.slice(atReady);
    expect(afterReady.filter((request) => request.url() === asset)).toHaveLength(1);
    const origin = new URL(page.url()).origin;
    expect(afterReady.map((request) => [request.method(), new URL(request.url()).origin]))
      .toEqual(afterReady.map(() => ['GET', origin]));
    await expectAccessibleFromTop(page, testInfo);
  });

  test('keeps the quote visible when the source-page request fails', async ({ page }) => {
    await page.route('**/source-pages.json', (route) => route.abort());
    await goToReed(page);
    const failed = page.waitForEvent('requestfailed', (request) => request.url().endsWith('/source-pages.json'));
    const panel = await openReedPath(page);
    await failed;
    await expectPlainQuotes(panel, 3);
  });

  test('a typed-in family path starts no source-page request', async ({ page }) => {
    const requests: Request[] = [];
    page.on('request', (request) => {
      if (request.url().endsWith('/source-pages.json')) requests.push(request);
    });
    await page.goto('./');
    await expectReady(page);
    const { eligibility } = await fillOwnFamily(page);
    await eligibility.selectOption('yes');
    await page.getByRole('button', { name: 'Work out shares' }).click();
    await page.locator('.land-owners').getByRole('button', { name: /Child/ }).click();
    await expectPlainQuotes(page.getByRole('dialog', { name: 'Child', exact: true }), 1);
    // Keep observing after the quote renders so its effects can run.
    await page.waitForTimeout(300);
    expect(requests).toHaveLength(0);
  });

  test('an edited family path and worksheet start no source-page request', async ({ page }) => {
    const requests: Request[] = [];
    page.on('request', (request) => {
      if (request.url().endsWith('/source-pages.json')) requests.push(request);
    });
    await goToReed(page);
    await addChild(page, 'Edited test child');
    await expect(landRows(page).getByText('Edited test child', { exact: true })).toBeVisible();
    const path = await openReedPath(page);
    await expect(path.locator('[data-quote-key]').first()).toBeVisible();
    await page.waitForTimeout(300);
    await expect(path.getByRole('link', { name: sourceLabel })).toHaveCount(0);
    expect(requests).toHaveLength(0);

    await page.goto('./#/worksheet?asof=1920-12-31');
    const worksheet = page.locator('[data-worksheet]');
    await expect(worksheet.locator('.case-label')).toContainText('Edited family');
    await expect(worksheet.locator('[data-quote-key]').first()).toBeVisible();
    await expect(worksheet.getByRole('link', { name: sourceLabel })).toHaveCount(0);
    await page.waitForTimeout(300);
    expect(requests).toHaveLength(0);
  });
});

test('shows every quote without a source link on the first path open while offline', async ({ context, page }) => {
  const errors: Error[] = [];
  page.on('pageerror', (error) => errors.push(error));
  await goToReed(page);
  await expect.poll(() => page.evaluate(() => Boolean(navigator.serviceWorker.controller))).toBe(true);
  await context.setOffline(true);
  await expect(page.locator('#engine-status').getByRole('status')).toHaveText(/Offline$/);
  const panel = await openReedPath(page);
  await page.waitForTimeout(300);
  await expectPlainQuotes(panel, 3);
  expect(errors).toEqual([]);
});

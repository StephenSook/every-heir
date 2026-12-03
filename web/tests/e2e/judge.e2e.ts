import { expect, test } from '@playwright/test';
import { expectAccessible, expectReady } from './privacy';

test('every_deep_link_resolves', async ({ page }, testInfo) => {
  await page.goto('./#/judge');
  await expectReady(page);
  const main = page.getByRole('main');
  await expect(main.getByRole('heading', { level: 1 })).toHaveText('Judge');
  await expect(main.locator('ol > li')).toHaveCount(4);
  await expectAccessible(page, testInfo);
  const links = await main.getByRole('link').evaluateAll((nodes) => nodes.map((node) => node.getAttribute('href')));
  const targets = new Map([
    ['#/?asof=1919-12-31', '[data-holdings-asof="1919-12-31"]'],
    ['#/owner/jc-reed?asof=1920-12-31', '[data-share-path]'],
    ['#/worksheet', '[data-worksheet]'],
    ['#/check', '[data-court-block]'],
    ['#/?start=own', '.own-family'],
  ]);
  expect(new Set(links)).toEqual(new Set(targets.keys()));
  for (const [hash, selector] of targets) {
    await main.locator(`a[href="${hash}"]`).first().click();
    await expect(page.locator(selector).first()).toBeVisible();
    await page.goBack();
    await expect(main.getByRole('heading', { level: 1 })).toHaveText('Judge');
  }
});

test('judge step four opens and focuses the family form once', async ({ page }) => {
  await page.goto('./#/judge');
  await expectReady(page);
  const main = page.getByRole('main');
  const step = main.locator('ol > li').nth(3);
  await expect(step.getByRole('heading')).toHaveText('Try your own family');
  await step.getByRole('link', { name: 'Start your own family' }).click();
  const heading = main.getByRole('heading', { name: 'Start your own family', exact: true });
  await expect(heading).toBeFocused();
  await expect(main.getByRole('button', { name: 'Try the 1899 court death' })).toBeVisible();
  await expect(page).toHaveURL(/#\/$/);

  await page.goBack();
  await expect(main.getByRole('heading', { name: 'Judge', exact: true })).toBeVisible();
  await page.goForward();
  await expect(main.locator('[data-holdings-asof]')).toBeVisible();
  await expect(heading).toHaveCount(0);

  await page.goto('./#/?start=own');
  await expect(heading).toBeFocused();
  await expect(page).toHaveURL(/#\/$/);
  await page.reload();
  await expectReady(page);
  await expect(heading).toHaveCount(0);
});

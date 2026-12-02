import { expect, test } from '@playwright/test';
import { expectAccessible, expectReady } from './privacy';

test('every_deep_link_resolves', async ({ page }, testInfo) => {
  await page.goto('./#/judge');
  await expectReady(page);
  const main = page.getByRole('main');
  await expect(main.getByRole('heading', { level: 1 })).toHaveText('Judge');
  await expect(main.locator('ol > li')).toHaveCount(3);
  await expectAccessible(page, testInfo);
  const links = await main.getByRole('link').evaluateAll((nodes) => nodes.map((node) => node.getAttribute('href')));
  const targets = new Map([
    ['#/?asof=1919-12-31', '[data-holdings-asof="1919-12-31"]'],
    ['#/owner/jc-reed?asof=1920-12-31', '[data-share-path]'],
    ['#/worksheet', '[data-worksheet]'],
    ['#/check', '[data-court-block]'],
  ]);
  expect(new Set(links)).toEqual(new Set(targets.keys()));
  for (const [hash, selector] of targets) {
    await main.locator(`a[href="${hash}"]`).first().click();
    await expect(page.locator(selector).first()).toBeVisible();
    await page.goBack();
    await expect(main.getByRole('heading', { level: 1 })).toHaveText('Judge');
  }
});

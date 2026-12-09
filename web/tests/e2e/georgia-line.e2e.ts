import { expect, test } from '@playwright/test';
import { expectAccessibleFromTop, expectReady } from './privacy';

// The footer names every state the page settles. A Georgia share and its worksheet name Georgia law.
const footerLine = 'Georgia, Florida, New York, North Carolina, South Carolina, Texas, Virginia and Alabama only. Not legal advice.';
const shareLine = 'Georgia law only. Not legal advice.';
const worksheetLine = 'Georgia law only. A worksheet to bring to a lawyer. Not legal advice.';

test('every share view names its states and says not legal advice', async ({ page }, testInfo) => {
  await page.goto('./');
  await expectReady(page);
  const main = page.getByRole('main');
  const footer = page.getByRole('contentinfo');
  // The Land screen says it once, in the footer, not again in the page above it.
  await expect(main.locator('[data-share-limit]')).toHaveCount(0);
  await expect(footer).toHaveText(footerLine);
  await expect(page.getByText(footerLine, { exact: true })).toHaveCount(1);

  // The path view shows fractions, so it carries the line too.
  await page.locator('[data-owner="jc-reed"] button').click();
  const path = page.locator('[data-share-path]');
  await expect(path).toBeVisible();
  await expect(path.locator('[data-share-limit]')).toHaveText(shareLine);
  await path.getByRole('button', { name: 'Close path' }).click();

  // The worksheet uses its own line, on screen and in print.
  await page.evaluate(() => { location.hash = '#/worksheet'; });
  await expect(main.locator('[data-worksheet]')).toBeVisible();
  await expect(main.locator('[data-share-limit]')).toHaveText([worksheetLine]);
  await expectAccessibleFromTop(page, testInfo);

  // A family typed in has the same one line, in the footer.
  await page.evaluate(() => { location.hash = '#/'; });
  await page.getByRole('button', { name: 'Start your own family', exact: true }).click();
  await page.getByRole('button', { name: 'Try the 1899 court death' }).click();
  await page.getByRole('combobox', { name: "Widow's election" }).selectOption('child_part');
  await page.getByRole('button', { name: 'Work out shares', exact: true }).click();
  await expect(main.locator('.land-owners')).toBeVisible();
  await expect(main.locator('[data-share-limit]')).toHaveCount(0);
  await expect(page.getByText(footerLine, { exact: true })).toHaveCount(1);
});

test('the footer names the states on every page, with and without scripts', async ({ page, browser, baseURL, viewport }) => {
  await page.goto('./');
  await expectReady(page);
  const footer = page.getByRole('contentinfo');
  for (const route of ['#/', '#/check', '#/judge']) {
    await page.evaluate((hash) => { location.hash = hash; }, route);
    await expect(footer, route).toHaveText(footerLine);
  }
  // The worksheet hides the footer and carries its own longer line.
  await page.evaluate(() => { location.hash = '#/worksheet'; });
  await expect(page.getByRole('main').locator('[data-share-limit]')).toHaveText([worksheetLine]);
  await expect(page.locator('body > footer')).toBeHidden();
  // Only the worksheet itself mentions bringing a worksheet to a lawyer.
  await page.evaluate(() => { location.hash = '#/'; });
  await expect(page.locator('body')).not.toContainText('Bring this worksheet');
  await expect(page.locator('body')).not.toContainText('worksheet to bring to a lawyer');

  const context = await browser.newContext({ baseURL, viewport, javaScriptEnabled: false });
  try {
    const plain = await context.newPage();
    await plain.goto('./');
    await expect(plain.getByRole('contentinfo')).toHaveText(footerLine);
  } finally {
    await context.close();
  }
});

import { expect, test } from '@playwright/test';
import { addChild, landRows } from './edit-fixture';
import { expectAccessible, expectReady, openMenuAction } from './privacy';

test('reload_offline_serves_whole_app', async ({ context, page }, testInfo) => {
  await page.goto('./');
  await expectReady(page);
  await expect.poll(() => page.evaluate(() => Boolean(navigator.serviceWorker.controller))).toBe(true);

  await context.setOffline(true);
  const response = await page.reload();
  expect(response?.ok()).toBe(true);
  await expect(page.getByRole('heading', { level: 1 })).toBeVisible();
  await expect(page.locator('#engine-status').getByRole('status')).toHaveText(/Verified in this tab.*Offline$/);
  expect(await page.evaluate(async () => {
    const fonts = await document.fonts.load('700 16px Phudu');
    return fonts.length > 0 && fonts.every((font) => font.status === 'loaded');
  })).toBe(true);

  await openMenuAction(page, 'Court check');
  await expect(page.getByRole('heading', { level: 1 })).toContainText('Court');
  await openMenuAction(page, 'Judge path');
  await expect(page.getByRole('heading', { name: 'Judge', exact: true })).toBeVisible();
  await page.getByRole('link', { name: /open J\. C\. Reed's two paths/i }).click();
  await expect(page.getByRole('dialog', { name: 'J. C. Reed' }).locator('[data-line-product]')).toHaveCount(2);
  await page.getByRole('button', { name: 'Close path' }).click();

  const child = 'Offline test child';
  await addChild(page, child);
  await expect(landRows(page).getByText(child)).toBeVisible();
  await openMenuAction(page, 'Print worksheet');
  await expect(page.getByRole('heading', { name: 'Worksheet' })).toBeVisible();
  await expect(page.getByRole('row', { name: new RegExp(child) })).toBeVisible();
  await expectAccessible(page, testInfo);
});

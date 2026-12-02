import { expect, test } from '@playwright/test';
import { expectAccessible, expectReady } from './privacy';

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
  await expectAccessible(page, testInfo);
});

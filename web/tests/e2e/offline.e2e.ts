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
  await openMenuAction(page, 'For judges');
  await expect(page.getByRole('heading', { name: 'For judges', exact: true })).toBeVisible();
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

test('link_preview_image_is_served_but_not_precached', async ({ page }) => {
  await page.goto('./');
  await expectReady(page);
  await expect.poll(() => page.evaluate(() => Boolean(navigator.serviceWorker.controller))).toBe(true);
  const cached = await page.evaluate(async () => (await Promise.all((await caches.keys()).map(async (name) =>
    (await (await caches.open(name)).keys()).map((request) => new URL(request.url).pathname)))).flat());
  expect(cached.some((path) => path.endsWith('/index.html'))).toBe(true);
  expect(cached.filter((path) => path.endsWith('/og.png'))).toEqual([]);
  // Link-preview crawlers still get it from the server.
  const served = await page.evaluate(async () => {
    const response = await fetch(new URL('og.png', document.baseURI));
    const bytes = new Uint8Array(await response.arrayBuffer());
    return { status: response.status, type: response.headers.get('content-type'), png: bytes[1] === 0x50 && bytes[2] === 0x4e };
  });
  expect(served).toEqual({ status: 200, type: 'image/png', png: true });
});

test('woff_fonts_are_served_but_not_precached', async ({ page }) => {
  await page.goto('./');
  await expectReady(page);
  await expect.poll(() => page.evaluate(() => Boolean(navigator.serviceWorker.controller))).toBe(true);
  const cached = await page.evaluate(async () => (await Promise.all((await caches.keys()).map(async (name) =>
    (await (await caches.open(name)).keys()).map((request) => new URL(request.url).pathname)))).flat());
  expect(cached.filter((path) => path.endsWith('.woff2')).length).toBeGreaterThan(0);
  expect(cached.filter((path) => path.endsWith('.woff'))).toEqual([]);
  // The stylesheet still lists each woff copy, and the server still serves it.
  const fonts = await page.evaluate(async () => {
    // A font URL in a stylesheet is relative to that stylesheet, not to the page.
    const urls = [...document.styleSheets].flatMap((sheet) => [...sheet.cssRules]
      .filter((rule): rule is CSSFontFaceRule => rule instanceof CSSFontFaceRule)
      .flatMap((rule) => [...rule.style.getPropertyValue('src').matchAll(/url\("?([^")]+\.woff)"?\)/g)]
        .map(([, url]) => new URL(url, sheet.href ?? document.baseURI).href)));
    return Promise.all([...new Set(urls)].map(async (url) => {
      const response = await fetch(url);
      const bytes = new Uint8Array(await response.arrayBuffer());
      return { status: response.status, woff: String.fromCharCode(...bytes.slice(0, 4)) === 'wOFF' };
    }));
  });
  expect(fonts.length).toBeGreaterThan(0);
  expect(fonts).toEqual(fonts.map(() => ({ status: 200, woff: true })));
});

// The GEDCOM reader is its own chunk, run only on a first import, and precached with the shell, so a
// first import works with no network at all.
test('first_gedcom_import_works_offline', async ({ context, page }) => {
  await page.goto('./');
  await expectReady(page);
  await expect.poll(() => page.evaluate(() => Boolean(navigator.serviceWorker.controller))).toBe(true);
  const cached = await page.evaluate(async () => (await Promise.all((await caches.keys()).map(async (name) =>
    (await (await caches.open(name)).keys()).map((request) => new URL(request.url).pathname)))).flat());
  expect(cached.filter((path) => /\/assets\/gedcom-import-[\w-]+\.js$/.test(path))).toHaveLength(1);

  await context.setOffline(true);
  const response = await page.reload();
  expect(response?.ok()).toBe(true);
  await expect(page.locator('#engine-status').getByRole('status')).toHaveText(/Verified in this tab.*Offline$/);
  await page.getByRole('button', { name: 'Start your own family', exact: true }).click();
  await page.getByRole('button', { name: 'Try a sample GEDCOM file', exact: true }).click();
  const review = page.getByRole('dialog', { name: 'Review GEDCOM draft' });
  await expect(review.getByText('This file has 11 people, 1 marriage, 10 child links and 3 deaths.', { exact: true })).toBeVisible();
  await expect(page.getByRole('alert')).toHaveCount(0);
});


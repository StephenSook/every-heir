import { expect, test, type Request } from '@playwright/test';
import { expectAccessible, expectReady } from './privacy';

test('no_request_after_ready', async ({ context, page }, testInfo) => {
  const requests: Request[] = [];
  context.on('request', (request) => requests.push(request));
  await page.goto('./');
  await expectReady(page);
  const atReady = requests.length;
  expect(atReady).toBeGreaterThan(0);
  await expect.poll(() => page.evaluate(() => Boolean(navigator.serviceWorker.controller))).toBe(true);
  // Observe a quiet interval after startup. Axe opens a frame, so run it afterward.
  await new Promise((resolve) => setTimeout(resolve, 1000));
  expect(requests.slice(atReady).map((request) => request.url())).toEqual([]);

  await expectAccessible(page, testInfo);
});

test('only_get_only_same_origin', async ({ context, page }, testInfo) => {
  const requests: Request[] = [];
  context.on('request', (request) => requests.push(request));
  await page.goto('./');
  await expectReady(page);
  await expect.poll(() => page.evaluate(() => Boolean(navigator.serviceWorker.controller))).toBe(true);
  const origin = new URL(page.url()).origin;
  expect(requests.some((request) => request.url().endsWith('.wasm'))).toBe(true);
  expect(requests.map((request) => [request.method(), new URL(request.url()).origin]))
    .toEqual(requests.map(() => ['GET', origin]));
  const policy = page.locator('meta[http-equiv="Content-Security-Policy"]');
  await expect(policy).toHaveAttribute('content', /connect-src 'self';/);
  await expectAccessible(page, testInfo);
});

test('no_request_during_or_after_edit', () => {
  test.fixme(true, 'Requires the W6 edit, replay, and refusal flows.');
});

test('typed_family_not_in_url_or_storage', () => {
  test.fixme(true, 'Requires W6 to enter and edit a family before checking URLs and storage.');
});

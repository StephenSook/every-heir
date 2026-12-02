import { expect, test } from '@playwright/test';
import { expectAccessible, expectReady } from './privacy';

test('works_under_a_sub_path', async ({ page }, testInfo) => {
  const requests: string[] = [];
  page.context().on('request', (request) => requests.push(request.url()));
  await page.goto('./');
  await expectReady(page);
  await expect.poll(() => page.evaluate(() => Boolean(navigator.serviceWorker.controller))).toBe(true);

  const path = testInfo.project.name === 'static-subpath' ? '/every-heir/' : '/';
  expect(new URL(page.url()).pathname).toBe(path);
  const registration = await page.evaluate(async () => {
    const current = await navigator.serviceWorker.getRegistration();
    return { scope: current?.scope, script: current?.active?.scriptURL };
  });
  expect(registration).toEqual({
    scope: new URL(path, page.url()).href,
    script: new URL('sw.js', page.url()).href,
  });
  expect(requests.some((url) => url.endsWith('.wasm'))).toBe(true);
  expect(requests.filter((url) => !url.startsWith(registration.scope!))).toEqual([]);
  await expectAccessible(page, testInfo);
});

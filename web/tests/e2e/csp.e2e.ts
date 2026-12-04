import { expect, test } from '@playwright/test';
import { origin } from './ports';
import { expectAccessible, expectReady } from './privacy';

test('planted_outside_fetch_is_refused_in_page_and_worker', async ({ page, request }, testInfo) => {
  const workerPromise = page.waitForEvent('worker');
  const document = await page.goto('./');
  const worker = await workerPromise;
  const workerScript = await request.get(worker.url());
  await expectReady(page);

  for (const response of [document, workerScript]) {
    expect(response?.ok()).toBe(true);
    const policy = response?.headers()['content-security-policy'];
    expect(policy).toContain("connect-src 'self';");
    expect(policy).toContain("worker-src 'self';");
    expect(policy).toContain("frame-ancestors 'none';");
    expect(policy).not.toMatch(/'unsafe-(inline|eval)'/);
  }
  expect(workerScript.headers()['cache-control']).toBe('public, max-age=31536000, immutable');
  const sw = await request.get(new URL('sw.js', page.url()).href);
  expect(sw.ok()).toBe(true);
  expect(sw.headers()['service-worker-allowed']).toBe('/');
  expect(sw.headers()['cache-control']).toBe('no-cache');

  // The same file is reachable on a second localhost origin. A no-cors
  // fetch would resolve as an opaque response if the CSP allowed it.
  const outside = `${origin(1)}/manifest.webmanifest`;
  expect((await request.get(outside)).ok()).toBe(true);
  const bytes = await worker.evaluate(async (url) => (await fetch(url)).arrayBuffer()
    .then((buffer) => buffer.byteLength), new URL('manifest.webmanifest', page.url()).href);
  expect(bytes).toBeGreaterThan(0);

  function probe(url: string) {
    return fetch(url, { mode: 'no-cors' }).then(
      (response) => response.type,
      (error: Error) => error.name,
    );
  }

  expect(await page.evaluate(probe, outside)).toBe('TypeError');
  expect(await worker.evaluate(probe, outside)).toBe('TypeError');
  await expectAccessible(page, testInfo);
});

test('the_served_page_links_its_manifest_with_credentials', async ({ page, request }) => {
  // A browser fetches the manifest without cookies unless the link asks for them, so a preview behind
  // a login could not install the page as an app.
  const response = await request.get('./');
  expect(response.ok()).toBe(true);
  expect(await response.text()).toContain('<link rel="manifest" href="./manifest.webmanifest" crossorigin="use-credentials">');
  await page.goto('./');
  await expect(page.locator('link[rel="manifest"]')).toHaveAttribute('crossorigin', 'use-credentials');
  expect(await page.locator('link[rel="manifest"]').evaluate((link: HTMLLinkElement) => link.crossOrigin)).toBe('use-credentials');
});

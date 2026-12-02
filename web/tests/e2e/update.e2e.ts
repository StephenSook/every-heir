import { readFile, readdir } from 'node:fs/promises';
import { createServer } from 'node:http';
import { extname, join, relative, sep } from 'node:path';
import { fileURLToPath } from 'node:url';
import { expect, test, type Page } from '@playwright/test';
import { expectAccessible, expectReady } from './privacy';

const types: Record<string, string> = {
  '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.json': 'application/json',
  '.wasm': 'application/wasm', '.woff': 'font/woff', '.woff2': 'font/woff2',
  '.png': 'image/png', '.svg': 'image/svg+xml', '.webmanifest': 'application/manifest+json',
};

function controllerVersion(page: Page) {
  return page.evaluate(() => new Promise<number | null>((resolve) => {
    const worker = navigator.serviceWorker.controller;
    if (!worker) return resolve(null);
    const { port1, port2 } = new MessageChannel();
    port1.onmessage = ({ data }) => {
      port1.close();
      resolve(Number(data));
    };
    worker.postMessage({ type: 'TEST_FIXTURE_VERSION' }, [port2]);
  }));
}

test('the waiting service worker takes over only after Update ready is pressed', async ({ page }, testInfo) => {
  const dist = fileURLToPath(new URL('../../dist/', import.meta.url));
  const entries = (await readdir(dist, { recursive: true, withFileTypes: true }))
    .filter((entry) => entry.isFile());
  const assets = new Map(await Promise.all(entries.map(async (entry) => {
    const file = join(entry.parentPath, entry.name);
    return ['/' + relative(dist, file).split(sep).join('/'), await readFile(file)] as const;
  })));
  const serviceWorker = assets.get('/sw.js');
  expect(serviceWorker?.length ?? 0).toBeGreaterThan(0);

  // Test fixture: serve two distinct revisions of the real generated worker.
  // Its fetch, waiting, and update handlers remain unmodified.
  let revision = 1;
  let installWaiting = false;
  let releaseInstall!: () => void;
  const finishInstall = new Promise<void>((resolve) => { releaseInstall = resolve; });
  const server = createServer((request, response) => {
    const { pathname } = new URL(request.url ?? '/', 'http://127.0.0.1');
    if (pathname === '/test-fixture-install') {
      installWaiting = true;
      void finishInstall.then(() => response.writeHead(200, { 'Cache-Control': 'no-store' }).end());
      return;
    }
    const path = pathname === '/' ? '/index.html' : pathname;
    const bytes = assets.get(path);
    if (!bytes) return response.writeHead(404).end();
    response.writeHead(200, { 'Content-Type': types[extname(path)] ?? 'application/octet-stream', 'Cache-Control': 'no-cache' });
    if (path === '/sw.js') {
      response.write(bytes);
      response.end(`\nself.addEventListener('message', event => {
        if (event.data?.type === 'TEST_FIXTURE_VERSION') event.ports[0].postMessage(${revision});
      });
      ${revision === 2 ? "self.addEventListener('install', event => event.waitUntil(fetch('/test-fixture-install')));" : ''}`);
      return;
    }
    response.end(bytes);
  });
  await new Promise<void>((resolve, reject) => {
    server.once('error', reject);
    server.listen(0, '127.0.0.1', resolve);
  });
  try {
    const address = server.address();
    if (!address || typeof address === 'string') throw new Error('The fixture has no TCP address.');
    await page.goto(`http://127.0.0.1:${address.port}/`);
    await test.step('First version boots', () => expectReady(page));
    await expect.poll(() => controllerVersion(page)).toBe(1);
    const update = page.getByRole('button', { name: 'Update ready' });
    await expect(update).toHaveCount(0);

    revision = 2;
    await page.evaluate(async () => (await navigator.serviceWorker.ready).update().then(() => undefined));
    await expect.poll(() => installWaiting).toBe(true);
    await page.reload();
    await test.step('An update still installing cannot block the active app', () => expectReady(page));
    expect(await controllerVersion(page)).toBe(1);
    await expect(update).toHaveCount(0);
    releaseInstall();
    await expect(update).toBeVisible();
    expect(await controllerVersion(page)).toBe(1);
    const reload = page.waitForEvent('load');
    await update.click();
    await reload;
    await test.step('The accepted version reloads and verifies', () => expectReady(page));
    await expect.poll(() => controllerVersion(page)).toBe(2);
    await expect(update).toHaveCount(0);
    await expectAccessible(page, testInfo);
  } finally {
    releaseInstall();
    server.closeAllConnections();
    await new Promise<void>((resolve) => server.close(() => resolve()));
  }
});

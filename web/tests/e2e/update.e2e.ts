import { execFile } from 'node:child_process';
import { readFile, readdir } from 'node:fs/promises';
import { createServer } from 'node:http';
import { extname, join, relative, sep } from 'node:path';
import { fileURLToPath } from 'node:url';
import { promisify } from 'node:util';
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

async function readAssets(dir: string) {
  const entries = (await readdir(dir, { recursive: true, withFileTypes: true }))
    .filter((entry) => entry.isFile());
  return new Map(await Promise.all(entries.map(async (entry) => {
    const file = join(entry.parentPath, entry.name);
    return ['/' + relative(dir, file).split(sep).join('/'), await readFile(file)] as const;
  })));
}

async function expectVerifiedBuild(page: Page, sha: string) {
  await expectReady(page);
  await expect(page.locator('meta[name="every-heir-build"]')).toHaveAttribute('content', sha);
  expect(await page.evaluate(async () => {
    const receipt = await fetch(new URL('build.json', document.baseURI));
    return (await receipt.json()).build_sha;
  })).toBe(sha);
}

test('a returning tab keeps one verified build until Update ready is pressed', async ({ context, page }, testInfo) => {
  const web = fileURLToPath(new URL('../../', import.meta.url));
  const first = await readAssets(join(web, 'dist'));
  const firstSha = JSON.parse(first.get('/build.json')!.toString()).build_sha as string;
  const nextSha = firstSha === 'a'.repeat(40) ? 'b'.repeat(40) : 'a'.repeat(40);
  const nextDist = testInfo.outputPath('update-build');
  // Test fixture: Vite builds both shells, receipts, and precache manifests.
  await promisify(execFile)(process.execPath, ['node_modules/vite/bin/vite.js', 'build', '--outDir', nextDist], {
    cwd: web,
    env: { ...process.env, EVERY_HEIR_BUILD_SHA: nextSha },
  });
  const next = await readAssets(nextDist);
  expect(JSON.parse(next.get('/build.json')!.toString()).build_sha).toBe(nextSha);
  expect(next.get('/index.html')!.toString()).toContain(`content="${nextSha}"`);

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
    const bytes = (revision === 1 ? first : next).get(path);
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
    await test.step('First version boots', () => expectVerifiedBuild(page, firstSha));
    await expect.poll(() => controllerVersion(page)).toBe(1);
    const update = page.getByRole('button', { name: 'Update ready' });
    await expect(update).toHaveCount(0);

    revision = 2;
    await page.evaluate(async () => (await navigator.serviceWorker.ready).update().then(() => undefined));
    await expect.poll(() => installWaiting).toBe(true);
    await page.reload();
    await test.step('An installing update leaves the first build verified', () => expectVerifiedBuild(page, firstSha));
    expect(await controllerVersion(page)).toBe(1);
    await expect(update).toHaveCount(0);
    releaseInstall();
    await expect(update).toBeVisible();
    for (const path of ['/index.html?source=test', '/?', '/index.html?', '/?#/judge']) {
      await test.step(`A waiting update leaves the first build verified at ${path}`, async () => {
        await page.goto(new URL(path, page.url()).href);
        await expectVerifiedBuild(page, firstSha);
        await expect(update).toBeVisible();
        expect(await controllerVersion(page)).toBe(1);
      });
    }
    const reload = page.waitForEvent('load');
    await update.click();
    await reload;
    await test.step('The accepted version reloads and verifies', () => expectVerifiedBuild(page, nextSha));
    await expect.poll(() => controllerVersion(page)).toBe(2);
    await expect(update).toHaveCount(0);
    await expectAccessible(page, testInfo);
    await context.setOffline(true);
    await page.reload();
    await test.step('The accepted version verifies offline', () => expectVerifiedBuild(page, nextSha));
  } finally {
    releaseInstall();
    server.closeAllConnections();
    await new Promise<void>((resolve) => server.close(() => resolve()));
  }
});

import { mkdtemp, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { chromium, expect, firefox, test, webkit, type BrowserContext, type Page, type Request } from '@playwright/test';
import { addChild, landRows } from './edit-fixture';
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

test('no_request_during_or_after_edit', async ({ context, page }) => {
  const requests: Request[] = [];
  context.on('request', (request) => requests.push(request));
  await page.goto('./');
  await expectReady(page);
  expect(requests.length).toBeGreaterThan(0);
  const atReady = requests.length;
  await addChild(page, 'Network test child');
  await expect(landRows(page).getByText('Network test child')).toBeVisible();
  await page.getByRole('button', { name: 'Edit family' }).click();
  const sheet = page.getByRole('dialog', { name: 'Edit family' });
  await sheet.getByRole('tab', { name: 'Try to break it' }).click();
  await sheet.getByRole('button', { name: 'Own grandfather' }).click();
  await expect(sheet.getByRole('alert')).toContainText('cycle');
  await sheet.getByRole('button', { name: 'Close edit' }).click();
  await page.getByRole('button', { name: 'Undo edit' }).click();
  await expect(landRows(page).getByText('Network test child')).toHaveCount(0);
  await new Promise((resolve) => setTimeout(resolve, 1000));
  expect(requests.slice(atReady).map((request) => request.url())).toEqual([]);
});

async function storedState(page: Page) {
  return page.evaluate(async () => {
    const cache = await Promise.all((await caches.keys()).sort().map(async (name) => {
      const store = await caches.open(name);
      const contents = await Promise.all((await store.keys()).map(async (request) => {
        const response = await store.match(request);
        const type = response?.headers.get('content-type') ?? '';
        return [request.url, /json|text|javascript/.test(type) ? await response?.text() : null];
      }));
      return [name, contents];
    }));
    const directory = await navigator.storage.getDirectory?.();
    const files: string[] = [];
    if (directory) {
      const entries = directory as FileSystemDirectoryHandle & { keys: () => AsyncIterableIterator<string> };
      for await (const name of entries.keys()) files.push(name);
    }
    return {
      local: { ...localStorage }, session: { ...sessionStorage }, cache,
      databases: await indexedDB.databases(), files,
    };
  });
}

async function checkTypedFamily(context: BrowserContext, page: Page) {
  const requests: Request[] = [];
  context.on('request', (request) => requests.push(request));
  await page.goto('./');
  await expectReady(page);
  const url = page.url();
  const before = await storedState(page);
  const cookies = await context.cookies();
  expect(before.cache.length).toBeGreaterThan(0);
  expect(before.databases).toEqual([]);
  expect(before.files).toEqual([]);

  const name = 'Private child 7e2c6c';
  await addChild(page, name);
  await expect(landRows(page).getByText(name)).toBeVisible();
  expect(page.url()).toBe(url);
  const state = await storedState(page);
  expect(JSON.stringify(state)).not.toContain('7e2c6c');
  expect(state).toEqual(before);
  expect(await context.cookies()).toEqual(cookies);
  expect(requests.map((request) => request.url()).join('\n')).not.toContain('7e2c6c');
  await page.reload();
  await expectReady(page);
  await expect(page.getByText(name)).toHaveCount(0);
  await expect(page.getByRole('heading', { level: 1 })).toContainText('8 owners');
}

test('typed_family_not_in_url_or_storage', async ({ browserName, baseURL, viewport }) => {
  // WebKit refuses origin-private file access in a private context. Use a fresh disk profile
  // so every storage API in this check can actually hold data in each browser.
  const profile = await mkdtemp(join(tmpdir(), 'every-heir-privacy-'));
  try {
    const context = await { chromium, webkit, firefox }[browserName].launchPersistentContext(profile, { baseURL, viewport });
    try {
      await checkTypedFamily(context, context.pages()[0] ?? await context.newPage());
    } finally {
      await context.close();
    }
  } finally {
    await rm(profile, { recursive: true, force: true });
  }
});

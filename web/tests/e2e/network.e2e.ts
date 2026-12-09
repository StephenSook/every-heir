import { mkdtemp, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { chromium, expect, firefox, test, webkit, type BrowserContext, type Locator, type Page, type Request } from '@playwright/test';
import { addChild, landRows } from './edit-fixture';
import { fillOwnFamily } from './own-family-fixture';
import { expectAccessible, expectReady, openMenuAction } from './privacy';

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

async function withRealStorage({ browserName, baseURL, viewport }: {
  browserName: 'chromium' | 'webkit' | 'firefox'; baseURL: string | undefined; viewport: { width: number; height: number } | null;
}, check: (context: BrowserContext, page: Page) => Promise<void>) {
  // WebKit refuses origin-private file access in a private context. Use a fresh disk profile
  // so every storage API in this check can actually hold data in each browser.
  const profile = await mkdtemp(join(tmpdir(), 'every-heir-privacy-'));
  try {
    const context = await { chromium, webkit, firefox }[browserName].launchPersistentContext(profile, { baseURL, viewport });
    try {
      await check(context, context.pages()[0] ?? await context.newPage());
    } finally {
      await context.close();
    }
  } finally {
    await rm(profile, { recursive: true, force: true });
  }
}

test('typed_family_not_in_url_or_storage', async ({ browserName, baseURL, viewport }) => {
  await withRealStorage({ browserName, baseURL, viewport }, checkTypedFamily);
});

test('private entry and worksheet make no requests or storage changes', async ({ browserName, baseURL, viewport }) => {
  await withRealStorage({ browserName, baseURL, viewport }, async (context, page) => {
    const requests: Request[] = [];
    context.on('request', (request) => requests.push(request));
    await page.addInitScript(() => {
      window.print = () => { document.body.dataset.printInvoked = 'yes'; };
    });
    await page.emulateMedia({ reducedMotion: 'reduce' });
    await page.goto('./');
    await expectReady(page);
    await expect.poll(() => page.evaluate(() => Boolean(navigator.serviceWorker.controller))).toBe(true);
    const before = await storedState(page);
    const cookies = await context.cookies();
    const atReady = requests.length;
    expect(atReady).toBeGreaterThan(0);
    expect(before.cache.length).toBeGreaterThan(0);
    expect(before.databases).toEqual([]);
    expect(before.files).toEqual([]);

    const marker = 'privacy-1a2b3c';
    // Prove the same storage read finds a planted value, then remove the control.
    await page.evaluate((value) => sessionStorage.setItem('privacy-test-control', value), marker);
    expect(JSON.stringify(await storedState(page))).toContain(marker);
    await page.evaluate(() => sessionStorage.removeItem('privacy-test-control'));

    const { name, eligibility } = await fillOwnFamily(page, ` ${marker}`);
    // The notice at the start of the form says what this test checks: no request carries the
    // family, storage is unchanged, and a reload clears it. A family link is only made when asked.
    const notice = page.locator('[data-privacy-notice]');
    await expect(notice.getByRole('heading')).toHaveText('Your family stays on this device');
    await expect(notice.locator(':scope > p')).toHaveText('Nothing you type is sent anywhere. Every Heir has no account and stores '
      + 'nothing on a server. What you type stays in this tab and is gone when you close or reload it, unless you save a '
      + 'family file or print the worksheet. Copy link puts your family into a link. Anyone with that link can open it. '
      + 'A browser that opens it can keep it in its history.');
    const why = notice.locator('details');
    await expect(why.locator('p')).toBeHidden();
    // Tall enough to tap, with a closed arrow that turns to an open one, and it opens and closes
    // from the keyboard.
    const summary = why.locator('summary');
    const arrow = () => summary.evaluate((element) => getComputedStyle(element, '::before').content);
    expect(Math.round((await summary.boundingBox())!.height * 100) / 100).toBeGreaterThanOrEqual(44);
    expect(await arrow()).toBe('"\u25B6"');
    await summary.focus();
    await page.keyboard.press('Enter');
    await expect(why.locator('p')).toBeVisible();
    expect(await arrow()).toBe('"\u25BC"');
    await page.keyboard.press('Enter');
    await expect(why.locator('p')).toBeHidden();
    expect(await arrow()).toBe('"\u25B6"');
    await why.getByText('Why this matters', { exact: true }).click();
    await expect(why.locator('p')).toHaveText("Some buyers look for heirs who don't know they own a share, buy it cheaply, "
      + "and then ask a court to divide or sell the whole property. A list of your family's owners can help them. Keep your "
      + 'family file, link and worksheet private, and share them only with your lawyer.');
    await eligibility.selectOption('no');
    await page.getByRole('button', { name: 'Work out shares' }).click();
    await expect(page.getByRole('alert')).toContainText('child_not_eligible');
    await eligibility.selectOption('yes');
    await page.getByRole('button', { name: 'Work out shares' }).click();
    await expect(landRows(page).getByText(name('Child'))).toBeVisible();
    await page.locator('.land-owners').getByRole('button', { name: /Child/ }).click();
    await expect(page.getByRole('dialog', { name: name('Child') })).toBeVisible();
    expect(new URL(page.url()).hash).toBe('#/');
    await page.getByRole('button', { name: 'Close path' }).click();
    await page.getByRole('button', { name: 'Open worksheet' }).click();
    await expect(page.getByRole('row', { name: /Child.*1\/2/ })).toBeVisible();
    expect(new URL(page.url()).hash).toBe('#/worksheet');
    expect(new URL(page.url()).search).toBe('');
    await page.getByRole('button', { name: 'Print worksheet' }).click();
    await expect(page.locator('body')).toHaveAttribute('data-print-invoked', 'yes');
    for (const [action, headline] of [['Court check', 'Court check'], ['For judges', 'For judges'], ['Land', '2 owners']]) {
      await openMenuAction(page, action);
      await expect(page.getByRole('heading', { level: 1 })).toContainText(headline);
      expect(await page.evaluate(() => JSON.stringify([
        location.href, document.referrer, history.state, document.cookie,
      ]))).not.toContain(marker);
    }
    await expect(landRows(page).getByText(name('Child'))).toBeVisible();
    const after = await storedState(page);
    expect(JSON.stringify(after)).not.toContain(marker);
    expect(after).toEqual(before);
    expect(await context.cookies()).toEqual(cookies);
    expect(JSON.stringify(requests.map((request) => [request.url(), request.postData()]))).not.toContain(marker);
    expect(requests.slice(atReady).map((request) => [request.method(), request.url(), request.postData()])).toEqual([]);

    await page.getByRole('button', { name: 'Open worksheet' }).click();
    // A typed family's worksheet says it is private, on screen and printed.
    const privateLine = page.locator('[data-worksheet-private]');
    await expect(privateLine).toHaveText("Private. This lists your family's owners. Share it only with your lawyer.");
    await page.emulateMedia({ media: 'print' });
    await expect(privateLine).toBeVisible();
    await page.emulateMedia({ media: 'screen' });
    await page.reload();
    await expectReady(page);
    await expect(page.getByText(name('Child'), { exact: true })).toHaveCount(0);
    await expect(page.getByText(name('Home tract'), { exact: true })).toHaveCount(0);
    await expect(page.getByRole('heading', { name: 'Worksheet' })).toBeVisible();
    await expect(page.getByRole('row', { name: /J\. C\. Reed/ })).toBeVisible();
    // The court family's worksheet lists a public court record, not the reader's family.
    await expect(privateLine).toHaveCount(0);
  });
});

test('name and place fields ask the browser not to spellcheck, correct or remember them', async ({ page }) => {
  // A browser's enhanced spellcheck can send field text to its maker. Every field that takes a
  // person's name or a place turns spellcheck, autocorrect and autocomplete off.
  const expectPrivateField = async (field: Locator, label: string) => {
    await expect(field, label).toHaveAttribute('spellcheck', 'false');
    await expect(field, label).toHaveAttribute('autocorrect', 'off');
    await expect(field, label).toHaveAttribute('autocomplete', 'off');
  };
  await page.goto('./');
  await expectReady(page);
  await fillOwnFamily(page);
  for (const label of ['First holder', 'Tract name']) {
    await expectPrivateField(page.getByLabel(label, { exact: true }), label);
  }
  const names = page.getByRole('group', { name: /^Heir \d+$/ }).getByLabel('Name or role');
  await expect(names).toHaveCount(2);
  for (const field of await names.all()) await expectPrivateField(field, 'Name or role');
  // And every other free-text field of the family, the share and the death date included: a sweep of
  // every text input and text area in the form, so a field added later can't miss it.
  const free = await page.locator('.own-family form').evaluate((form) => [...form.querySelectorAll('input, textarea')]
    .filter((field) => field instanceof HTMLTextAreaElement || ['text', 'search', ''].includes(field.getAttribute('type') ?? ''))
    .map((field) => ({ label: field.closest('label')?.firstChild?.textContent?.trim() ?? field.getAttribute('name') ?? '',
      private: field.getAttribute('spellcheck') === 'false' && field.getAttribute('autocorrect') === 'off'
        && field.getAttribute('autocomplete') === 'off' })));
  expect(free.map(({ label }) => label)).toEqual(expect.arrayContaining(['First holder share', 'Date of death or range']));
  expect(free.length).toBeGreaterThanOrEqual(6);
  expect(free.filter((field) => !field.private)).toEqual([]);

  await page.getByRole('button', { name: 'Back to court family' }).click();
  await page.getByRole('button', { name: 'Edit family' }).click();
  const sheet = page.getByRole('dialog', { name: 'Edit family' });
  await expectPrivateField(sheet.getByLabel('Name or role'), 'Edit sheet name');
});

import { expect, test, type Page, type Request } from '@playwright/test';
import { addChild, landRows } from './edit-fixture';
import { fillOwnFamily } from './own-family-fixture';
import { expectAccessibleFromTop, expectReady } from './privacy';

// Sharing is opt-in. Typing and editing never change the address bar, and only Copy link puts a
// family into a link. The clipboard is a stub here, so every browser can read back what was copied
// without a permission prompt.
test.beforeEach(async ({ page }) => {
  await page.addInitScript(() => {
    let text = '';
    Object.defineProperty(navigator, 'clipboard', { configurable: true, value: {
      writeText: async (value: string) => { text = value; },
      readText: async () => text,
    } });
  });
});

const before = 'Copy link puts this family into a link. Anyone with the link can open this family.';

async function copyFamily(page: Page) {
  const address = page.url();
  const panel = page.locator('.family-link-panel');
  await expect(panel.getByRole('status')).toHaveText(before);
  await panel.getByRole('button', { name: 'Copy link', exact: true }).focus();
  await page.keyboard.press('Enter');
  await expect(panel.getByRole('status')).toHaveText('Link copied. Anyone with the link can open this family.');
  const link = await page.evaluate(() => navigator.clipboard.readText());
  // Copying puts the family on the clipboard only. The address bar is what it was.
  expect(page.url()).toBe(address);
  const url = new URL(link);
  expect(url.origin + url.pathname).toBe(new URL(address).origin + new URL(address).pathname);
  expect(url.search).toBe('');
  expect(url.hash).toMatch(/^#\/\?(?:family=[a-z-]+&)?share=v1\.[A-Za-z0-9_-]+&shareDate=\d{4}-\d{2}-\d{2}$/);
  return link;
}

async function shares(page: Page) {
  await expect(landRows(page)).toBeVisible();
  return (await landRows(page).getByRole('listitem').allTextContents()).sort();
}

// What reaches the server: a GET for the page's own files, with no body. The family rides after #,
// so neither its token nor a name is in any path, query or header.
function expectOnlyOwnFiles(requests: Request[], origin: string, secrets: string[]) {
  expect(requests.length).toBeGreaterThan(0);
  for (const request of requests) {
    const url = new URL(request.url());
    expect([request.method(), url.origin, request.postData()]).toEqual(['GET', origin, null]);
    const wire = JSON.stringify([url.pathname, url.search, request.headers()]);
    for (const secret of secrets) expect(wire).not.toContain(secret);
  }
}

test('a typed family goes into a link only when Copy link is pressed', async ({ browser, context, page, viewport }, testInfo) => {
  const requests: Request[] = [];
  context.on('request', (request) => requests.push(request));
  await page.goto('./');
  await expectReady(page);
  const marker = 'link-4f1d';
  const { name, eligibility } = await fillOwnFamily(page, ` ${marker}`);
  // Start your own family opens the land's own address. Typing and working out shares leave it.
  const address = page.url();
  expect(new URL(address).hash).toBe('#/');
  await eligibility.selectOption('yes');
  await page.getByRole('button', { name: 'Work out shares' }).click();
  await expect(landRows(page).getByText(name('Child'), { exact: true })).toBeVisible();
  expect(page.url()).toBe(address);
  const original = await shares(page);
  const link = await copyFamily(page);
  const token = new URLSearchParams(new URL(link).hash.split('?')[1]).get('share')!;
  // The facts are compressed, so the link doesn't spell out a name.
  expect(link).not.toContain(marker);
  expectOnlyOwnFiles(requests, new URL(link).origin, [marker, token]);
  await expectAccessibleFromTop(page, testInfo);

  // The page never put the family in the address bar, so a reload clears it.
  await page.reload();
  await expectReady(page);
  await expect(page.getByText(name('Child'), { exact: true })).toHaveCount(0);
  await expect(page.getByRole('heading', { level: 1 })).toContainText('8 owners');

  // Someone opening the link gets the same family and shares, and no request carries it.
  const other = await browser.newContext({ serviceWorkers: 'block', viewport });
  try {
    const opened: Request[] = [];
    other.on('request', (request) => opened.push(request));
    const recipient = await other.newPage();
    await recipient.goto(link);
    await expect(landRows(recipient).getByText(name('Child'), { exact: true })).toBeVisible();
    await expect(recipient.getByText(name('Home tract'), { exact: true }).first()).toBeVisible();
    expect(await shares(recipient)).toEqual(original);
    expect(opened.some((request) => request.isNavigationRequest())).toBe(true);
    expectOnlyOwnFiles(opened, new URL(link).origin, [marker, token]);
    // A family opened from a link is in that tab's address bar, so a reload opens it again.
    await recipient.reload();
    await expect(landRows(recipient).getByText(name('Child'), { exact: true })).toBeVisible();
    expect(await shares(recipient)).toEqual(original);
  } finally {
    await other.close();
  }
});

test('an edited court family goes into a link only when asked, and the link replays its edits', async ({ page }) => {
  await page.goto('./');
  await expectReady(page);
  const address = page.url();
  // The court family as recorded is already its own link.
  await expect(page.getByRole('button', { name: 'Copy link', exact: true })).toHaveCount(0);
  await addChild(page, 'First added child');
  await expect(landRows(page).getByText('First added child', { exact: true })).toBeVisible();
  expect(page.url()).toBe(address);
  const first = await copyFamily(page);
  await addChild(page, 'Second added child');
  await expect(landRows(page).getByText('Second added child', { exact: true })).toBeVisible();
  expect(page.url()).toBe(address);
  // The line about the first copy goes with the edit: that link holds the family before it.
  await expect(page.locator('.family-link-panel').getByRole('status')).toHaveText(before);
  const original = await shares(page);
  const second = await copyFamily(page);
  expect(second).not.toBe(first);

  // A reload of the address the page never changed clears both edits.
  await page.reload();
  await expectReady(page);
  await expect(page.getByText('First added child', { exact: true })).toHaveCount(0);

  await page.goto(second);
  await expect(landRows(page).getByText('Second added child', { exact: true })).toBeVisible();
  await expect(page.getByText(/Reed v\. Norman .* Edited family/).first()).toBeVisible();
  expect(await shares(page)).toEqual(original);
  await expect(page.getByRole('button', { name: 'Copy link', exact: true })).toBeVisible();
  await page.goto(first);
  await expect(landRows(page).getByText('First added child', { exact: true })).toBeVisible();
  await expect(landRows(page).getByText('Second added child', { exact: true })).toHaveCount(0);

  // Reed's edits under another court family's name are refused, not replayed on the wrong family.
  await page.goto(second.replace('#/?', '#/?family=frady-v-irvin&'));
  await expect(page.getByRole('alert')).toHaveText('This family link could not be opened.');
});

test('a bad, unknown-version or long link shows a refusal and a way back', async ({ page }) => {
  const errors: Error[] = [];
  page.on('pageerror', (error) => errors.push(error));
  await page.goto('./#/?share=v1.invalid');
  await expect(page.getByRole('alert')).toHaveText('This family link could not be opened.');
  await page.goto('./#/?share=v2.abc');
  await expect(page.getByRole('alert')).toHaveText('This family link could not be opened.');
  await page.goto(`./#/?share=v1.${'a'.repeat(16_001)}`);
  await expect(page.getByRole('alert')).toHaveText('This family link is too long.');
  await page.getByRole('link', { name: 'Back to land' }).click();
  await expectReady(page);
  await expect(landRows(page).getByText('J. C. Reed', { exact: true })).toBeVisible();
  expect(errors).toEqual([]);
});

test('when the clipboard refuses, the link shows in a field to copy by hand', async ({ page }) => {
  await page.addInitScript(() => {
    Object.defineProperty(navigator, 'clipboard', { configurable: true, value: {
      writeText: async () => { throw new Error('Clipboard refused.'); },
      readText: async () => '',
    } });
  });
  await page.goto('./');
  await expectReady(page);
  const address = page.url();
  await addChild(page, 'Added child');
  await expect(landRows(page).getByText('Added child', { exact: true })).toBeVisible();
  const panel = page.locator('.family-link-panel');
  await panel.getByRole('button', { name: 'Copy link', exact: true }).click();
  await expect(panel.getByRole('status'))
    .toHaveText('The link did not copy. Select it below and copy it. Anyone with the link can open this family.');
  const link = await panel.getByRole('textbox', { name: 'Family link' }).inputValue();
  expect(new URL(link).hash).toMatch(/^#\/\?share=v1\.[A-Za-z0-9_-]+&shareDate=\d{4}-\d{2}-\d{2}$/);
  expect(page.url()).toBe(address);
  // The long link stays inside the page on a phone too.
  expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)).toBe(0);
});

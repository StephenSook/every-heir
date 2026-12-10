import { gunzipSync, gzipSync } from 'node:zlib';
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
    // Opening the link imports the family into the tab and takes the link out of the address bar,
    // so the recipient's reload clears it too, unless they copy it again.
    expect(new URL(recipient.url()).hash).toBe('#/');
    await recipient.reload();
    await expectReady(recipient);
    await expect(recipient.getByText(name('Child'), { exact: true })).toHaveCount(0);
    await expect(recipient.getByRole('heading', { level: 1 })).toContainText('8 owners');
    // The same link opened again gives the same shares.
    await recipient.goto(link);
    await expect(landRows(recipient).getByText(name('Child'), { exact: true })).toBeVisible();
    expect(await shares(recipient)).toEqual(original);
  } finally {
    await other.close();
  }
});

// Copy link appears with the first edit. A press the moment it appears, before the page has run
// its effects, still copies: here a script presses it as soon as it is in the page.
test('Copy link pressed the moment it appears after an edit copies the link', async ({ page }) => {
  await page.addInitScript(() => {
    new MutationObserver((_, observer) => {
      const button = document.querySelector('.family-link-panel button');
      if (!(button instanceof HTMLButtonElement)) return;
      observer.disconnect();
      button.click();
    }).observe(document, { subtree: true, childList: true });
  });
  await page.goto('./');
  await expectReady(page);
  await addChild(page, 'First added child');
  await expect(page.locator('.family-link-panel').getByRole('status'))
    .toHaveText('Link copied. Anyone with the link can open this family.');
  expect(await page.evaluate(() => navigator.clipboard.readText())).toMatch(/share=v1\./);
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
  // The link leaves the address bar once its family is in the tab. Only its date stays, as a land date.
  expect(new URL(page.url()).hash).toMatch(/^#\/\?asof=\d{4}-\d{2}-\d{2}$/);
  // An edit after opening is the tab's own. Opening the same link again is a fresh import without it.
  await addChild(page, 'Third added child');
  await expect(landRows(page).getByText('Third added child', { exact: true })).toBeVisible();
  await page.goto(second);
  await expect(landRows(page).getByText('Second added child', { exact: true })).toBeVisible();
  await expect(landRows(page).getByText('Third added child', { exact: true })).toHaveCount(0);
  expect(await shares(page)).toEqual(original);
  await page.goto(first);
  await expect(landRows(page).getByText('First added child', { exact: true })).toBeVisible();
  await expect(landRows(page).getByText('Second added child', { exact: true })).toHaveCount(0);

  // Reed's edits under another court family's name are refused, not replayed on the wrong family.
  await page.goto(second.replace('#/?', '#/?family=frady-v-irvin&'));
  await expect(page.getByRole('alert')).toHaveText('This family link could not be opened.');

  // The link names the court record its edits were made on. Edits made on any other record are refused.
  const url = new URL(second);
  const params = new URLSearchParams(url.hash.split('?')[1]);
  const payload = JSON.parse(gunzipSync(Buffer.from(params.get('share')!.slice('v1.'.length), 'base64url')).toString('utf8'));
  expect(payload.exportSha256).toMatch(/^[0-9a-f]{64}$/);
  params.set('share', `v1.${gzipSync(JSON.stringify({ ...payload, exportSha256: '0'.repeat(64) })).toString('base64url')}`);
  url.hash = `#/?${params}`;
  await page.goto(url.href);
  await expect(page.getByRole('alert')).toHaveText('This family link was made on another version of this court record, '
    + 'so its edits are not replayed.');
});

test('a link opened in a tab never comes back through Back or Forward', async ({ page }) => {
  await page.goto('./');
  await expectReady(page);
  const { name, eligibility } = await fillOwnFamily(page, ' back-9c2e');
  await eligibility.selectOption('yes');
  await page.getByRole('button', { name: 'Work out shares' }).click();
  await expect(landRows(page).getByText(name('Child'), { exact: true })).toBeVisible();
  const link = await copyFamily(page);
  await page.reload();
  await expectReady(page);
  await expect(page.getByText(name('Child'), { exact: true })).toHaveCount(0);

  // Open the link in this tab, then go back to the court family and press the browser's Back.
  await page.goto(link);
  await expect(landRows(page).getByText(name('Child'), { exact: true })).toBeVisible();
  expect(page.url()).not.toContain('share');
  await page.getByRole('button', { name: 'Back to court family', exact: true }).click();
  await expect(page.getByRole('heading', { level: 1 })).toContainText('8 owners');
  for (const step of ['back', 'forward'] as const) {
    if (step === 'back') await page.goBack();
    else await page.goForward();
    expect(page.url(), step).not.toContain('share');
    await expect(page.getByRole('heading', { level: 1 }), step).toContainText('8 owners');
    await expect(page.getByText(name('Child'), { exact: true }), step).toHaveCount(0);
  }
});

// An edited Reed family's link, opened again from a clean tab.
async function editedLink(page: Page, child: string) {
  await page.goto('./');
  await expectReady(page);
  await addChild(page, child);
  await expect(landRows(page).getByText(child, { exact: true })).toBeVisible();
  const link = await copyFamily(page);
  await page.reload();
  await expectReady(page);
  return link;
}

test("history across an import's edge takes the imported family away, with nothing cleared first", async ({ page }) => {
  const link = await editedLink(page, 'Linked child');
  const base = link.split('#')[0];
  // Court check, then the link, then a page inside the import.
  await page.goto(`${base}#/check`);
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Court check');
  await page.goto(link);
  await expect(landRows(page).getByText('Linked child', { exact: true })).toBeVisible();
  await page.goto(`${base}#/worksheet`);
  await expect(page.getByRole('heading', { name: 'Worksheet', exact: true })).toBeVisible();
  // Back inside the import keeps it.
  await page.goBack();
  await expect(landRows(page).getByText('Linked child', { exact: true })).toBeVisible();
  // Back across its edge takes it away, and Forward does not bring it back.
  await page.goBack();
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Court check');
  await page.goForward();
  await expectReady(page);
  await expect(page.getByRole('heading', { level: 1 })).toContainText('8 owners');
  await expect(page.getByText('Linked child', { exact: true })).toHaveCount(0);
  expect(page.url()).not.toContain('share');
});

test('a page back from the back-forward cache comes back without an imported family', async ({ page }) => {
  const link = await editedLink(page, 'Cached child');
  await page.goto(link);
  await expect(landRows(page).getByText('Cached child', { exact: true })).toBeVisible();
  // A browser restores such a page as it was left, so the page listens for the restore itself.
  await page.evaluate(() => window.dispatchEvent(new PageTransitionEvent('pageshow', { persisted: true })));
  await expectReady(page);
  await expect(page.getByText('Cached child', { exact: true })).toHaveCount(0);
  await expect(page.getByRole('heading', { level: 1 })).toContainText('8 owners');
});

test("an edited link opens straight on its own date, and drops a date the family's land can't show", async ({ page }) => {
  const link = await editedLink(page, 'Dated child');
  const withDate = (date: string) => {
    const url = new URL(link);
    const params = new URLSearchParams(url.hash.split('?')[1]);
    params.set('shareDate', date);
    url.hash = `#/?${params}`;
    return url.href;
  };
  // Every date the land shows from here on, so a first look at another date's shares would show.
  // A date counts when the shown date or its element changes: a later render of the land already on
  // screen, at the date already on screen, shows nothing new.
  await page.evaluate(() => {
    const seen: string[] = [];
    Object.assign(window, { seenDates: seen });
    const current = () => document.querySelector('#land .land-case time');
    let last = { element: current(), date: current()?.getAttribute('datetime') };
    new MutationObserver(() => {
      const element = current();
      const shown = element?.getAttribute('datetime');
      if (shown && (element !== last.element || shown !== last.date)) seen.push(shown);
      last = { element, date: shown };
    }).observe(document.getElementById('land')!, { subtree: true, childList: true, attributes: true, characterData: true });
  });
  // 1910 falls between J. J. Reed's death and Rachel Norman Reed's, inside the family's years.
  await page.goto(withDate('1910-12-31'));
  await expect(page.locator('#land .land-case time')).toHaveAttribute('datetime', '1910-12-31');
  await expect(page.getByRole('button', { name: 'Copy link', exact: true })).toBeVisible();
  expect(await page.evaluate(() => (window as unknown as { seenDates: string[] }).seenDates)).toEqual(['1910-12-31']);
  expect(new URL(page.url()).hash).toBe('#/?asof=1910-12-31');
  // A date long before any record is dropped: the land opens on its latest date, and the address keeps none.
  await page.goto(withDate('1700-01-01'));
  await expect(landRows(page).getByText('Dated child', { exact: true })).toBeVisible();
  await expect(page.locator('#land .land-case time')).not.toHaveAttribute('datetime', '1700-01-01');
  expect(new URL(page.url()).hash).toBe('#/');
});

test('a bad, unknown-version or long link shows a refusal and a way back', async ({ page }) => {
  const errors: Error[] = [];
  page.on('pageerror', (error) => errors.push(error));
  await page.goto('./#/?share=v1.invalid');
  await expect(page.getByRole('alert')).toHaveText('This family link could not be opened.');
  expect(new URL(page.url()).hash).toBe('#/');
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

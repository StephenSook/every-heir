import { expect, test, type Page } from '@playwright/test';
import { expectAccessibleFromTop, expectReady } from './privacy';

// Every route a judge opens, with one court family's owner open.
const routes = ['./', './#/owner/jc-reed?asof=1920-12-31', './#/check', './#/judge', './#/worksheet'];

// The control that has focus, unless some other element covers every point of it on screen (WCAG
// 2.4.11): the sticky header, the phone's sticky land bar, or a fixed loader. Points off screen don't
// count; the browser scrolls a focused control at least partly into view.
async function hiddenFocus(page: Page): Promise<string | null> {
  // The browser scrolls a newly focused control into view; measure once it has drawn twice.
  await page.evaluate(() => new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve))));
  return page.evaluate(() => {
    const element = document.activeElement;
    if (!(element instanceof HTMLElement) || element === document.body) return null;
    const rect = element.getBoundingClientRect();
    if (!rect.width || !rect.height) return null;
    const points = [[0.5, 0.5], [0.1, 0.1], [0.9, 0.1], [0.1, 0.9], [0.9, 0.9]]
      .map(([x, y]) => [rect.left + rect.width * x, rect.top + rect.height * y])
      .filter(([x, y]) => x >= 0 && y >= 0 && x < innerWidth && y < innerHeight);
    // No point on screen means nothing covers it: the walk measured before the scroll finished.
    if (!points.length) return null;
    const covers = points.map(([x, y]) => document.elementFromPoint(x, y));
    if (covers.some((top) => top && (element.contains(top) || top.contains(element)))) return null;
    const describe = (node: Element | null) => node ? `${node.tagName.toLowerCase()}${node.className ? `.${String(node.className).split(' ')[0]}` : ''}` : 'nothing';
    return `${describe(element)} "${(element.getAttribute('aria-label') ?? element.textContent ?? '').trim().slice(0, 40)}" under ${describe(covers[0] ?? null)}`;
  });
}

test('no focused control is hidden under a sticky or fixed bar, on any route', async ({ page, browserName }) => {
  // WebKit's Tab skips buttons and links by default, so only the other engines walk the pages.
  test.skip(browserName === 'webkit', 'WebKit Tab skips buttons and links by default');
  test.setTimeout(120_000);
  const hidden: string[] = [];
  const short: string[] = [];
  const capped: string[] = [];
  for (const route of routes) {
    await page.goto(route);
    await expectReady(page);
    await expect(page.locator('[data-honest-loader]')).toHaveCount(0, { timeout: 15_000 });
    // Forward, then back the same way: Shift+Tab scrolls each control in from the top, where the
    // header sits.
    for (const key of ['Tab', 'Shift+Tab']) {
      // Each control is known by identity, so two alike never end the walk early.
      const seen = new Set<number>();
      let ended = false;
      for (let step = 0; step < 150; step++) {
        await page.keyboard.press(key);
        const at = await page.evaluate(() => {
          const element = document.activeElement;
          if (!element || element === document.body) return -1;
          const walk = window as unknown as { focusWalk?: WeakMap<Element, number>; focusWalkNext?: number };
          const ids = walk.focusWalk ??= new WeakMap();
          if (!ids.has(element)) ids.set(element, walk.focusWalkNext = (walk.focusWalkNext ?? 0) + 1);
          return ids.get(element)!;
        });
        if (at === -1 || seen.has(at)) {
          ended = true;
          break;
        }
        seen.add(at);
        const found = await hiddenFocus(page);
        if (found) hidden.push(`${route} ${key}: ${found}`);
      }
      // The walk reached real controls on this route in this direction, so an empty list means something.
      if (seen.size < 3) short.push(`${route} ${key}: ${seen.size}`);
      // A walk that stops at the cap has not come back round, so later controls went unchecked.
      if (!ended) capped.push(`${route} ${key}`);
    }
  }
  expect(short).toEqual([]);
  expect(capped).toEqual([]);
  expect(hidden).toEqual([]);
});

test('every select on the edit sheet, the what-if and the own-family form is at least 24px tall', async ({ page }, testInfo) => {
  await page.goto('./');
  await expectReady(page);
  const heights: number[] = [];
  const measure = async (scope: ReturnType<Page['locator']>) => {
    for (const select of await scope.locator('select:visible').all()) heights.push((await select.boundingBox())!.height);
  };
  await page.locator('details.what-if > summary').click();
  await measure(page.locator('details.what-if'));
  await page.getByRole('button', { name: 'Edit family' }).click();
  const sheet = page.getByRole('dialog', { name: 'Edit family' });
  for (const tab of ['Add a person', 'Change a date']) {
    await sheet.getByRole('tab', { name: tab }).click();
    await measure(sheet);
  }
  await sheet.getByRole('button', { name: 'Close edit' }).click();
  await page.getByRole('button', { name: 'Start your own family', exact: true }).click();
  // The form's court example fills its child links, each with its selects.
  await page.getByRole('button', { name: /^Try the \d{4} court death$/ }).first().click();
  await expect(page.locator('#land .own-family select').first()).toBeVisible();
  // The court example moves focus to the widow's election, which scrolls the form down. That select
  // appears once the worker's rule eras arrive, which can be after the form fills, so wait for the
  // focus here: a late focus after the scroll to the top put a button under the header on CI.
  await expect(page.locator('#land .own-family').getByLabel("Widow's election")).toBeFocused();
  await measure(page.locator('#land .own-family'));
  // The sheet's Parent, Person and date selects, the what-if's, and the form's child link selects.
  expect(heights.length).toBeGreaterThanOrEqual(6);
  expect(heights.filter((height) => height < 24)).toEqual([]);
  // The form is scrolled by now, and axe reads a control under the sticky header as too small.
  await expectAccessibleFromTop(page, testInfo);
});

test('with forced colors on, the forms keep the native select and its arrow', async ({ page, browserName }) => {
  test.skip(browserName !== 'chromium', 'Playwright emulates forced colors in Chromium');
  await page.emulateMedia({ forcedColors: 'active' });
  await page.goto('./');
  await expectReady(page);
  await page.getByRole('button', { name: 'Edit family' }).click();
  const sheet = page.getByRole('dialog', { name: 'Edit family' });
  await sheet.getByRole('tab', { name: 'Change a date' }).click();
  // Forced colors drops the gradient caret, so the native box draws the arrow.
  const selects = sheet.locator('select:visible');
  await expect(selects).toHaveCount(2);
  for (const select of await selects.all()) {
    expect(await select.evaluate((element) => getComputedStyle(element).appearance)).toBe('auto');
    expect((await select.boundingBox())!.height).toBeGreaterThanOrEqual(24);
  }
});

// Every text field and select a reader can reach reads at 16 px or more: under that, an iPhone zooms
// the page when the field takes focus, and a browser's default field size is 11 px in Safari.
test('every text field and select reads at 16 px or more', async ({ page }) => {
  const small: string[] = [];
  const seen: string[] = [];
  const sweep = async (where: string) => {
    const fields = await page.evaluate(() => [...document.querySelectorAll(
      'input:not([type=hidden]):not([type=checkbox]):not([type=radio]):not([type=range]):not([type=file]), select, textarea')]
      .filter((field) => field.getClientRects().length > 0)
      .map((field) => ({ name: field.getAttribute('name') || field.id || field.tagName, size: parseFloat(getComputedStyle(field).fontSize) })));
    seen.push(...fields.map(({ name }) => name));
    small.push(...fields.filter(({ size }) => size < 16).map(({ name, size }) => `${where} ${name} ${size}px`));
  };
  await page.goto('./');
  await expectReady(page);
  await page.locator('details.what-if > summary').click();
  await sweep('what-if');
  await page.getByRole('banner').getByRole('button', { name: 'Menu', exact: true }).click();
  await expect(page.getByRole('dialog', { name: 'Menu' })).toBeVisible();
  await sweep('menu');
  await page.keyboard.press('Escape');
  await page.getByRole('button', { name: 'Edit family' }).click();
  const sheet = page.getByRole('dialog', { name: 'Edit family' });
  for (const tab of ['Add a person', 'Change a date']) {
    await sheet.getByRole('tab', { name: tab }).click();
    await sweep(`edit ${tab}`);
  }
  await sheet.getByRole('button', { name: 'Close edit' }).click();
  await page.getByRole('button', { name: 'Start your own family', exact: true }).click();
  await page.getByRole('button', { name: /^Try the \d{4} court death$/ }).first().click();
  await sweep('own family');
  for (const route of ['#/check', '#/judge']) {
    await page.goto(`./${route}`);
    await expectReady(page);
    await sweep(route);
  }
  // The law search box and the menu's search are among them.
  expect(seen).toEqual(expect.arrayContaining(['words', 'command-search']));
  expect(seen.length).toBeGreaterThanOrEqual(20);
  expect(small).toEqual([]);
});

// "Try it" and "Search" read at the page's own size in every browser, not a browser's default button
// size (11 px in Safari), and still fit on one line in the window.
test('the what-if and law search buttons read at the page size', async ({ page }) => {
  await page.goto('./');
  await expectReady(page);
  await page.locator('details.what-if > summary').click();
  const buttons = [page.locator('details.what-if').getByRole('button', { name: 'Try it', exact: true })];
  const sizes: number[] = [];
  const check = async () => {
    const body = await page.evaluate(() => parseFloat(getComputedStyle(document.body).fontSize));
    for (const button of buttons.splice(0)) {
      await expect(button).toBeVisible();
      const { size, right, wrapped } = await button.evaluate((element) => {
        const box = element.getBoundingClientRect();
        // The label on one line: its text has one line box.
        const range = document.createRange();
        range.selectNodeContents(element);
        const lines = new Set([...range.getClientRects()].filter((rect) => rect.width > 0).map((rect) => Math.round(rect.top)));
        return { size: parseFloat(getComputedStyle(element).fontSize), right: box.right, wrapped: lines.size > 1 };
      });
      expect(size).toBe(body);
      expect(size).toBeGreaterThanOrEqual(13);
      expect(right).toBeLessThanOrEqual(page.viewportSize()!.width);
      expect(wrapped).toBe(false);
      sizes.push(size);
    }
  };
  await check();
  await page.goto('./#/check');
  await expectReady(page);
  buttons.push(page.locator('.law-search').getByRole('button', { name: 'Search', exact: true }));
  await check();
  expect(sizes).toHaveLength(2);
});

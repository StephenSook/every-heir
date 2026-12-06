import { expect, test, type Page } from '@playwright/test';
import { expectReady } from './privacy';

// What the first screen shows down to the bar: where each part sits, the bar's columns, and its
// segments in order.
function firstScreen(page: Page) {
  return page.evaluate(async () => {
    await document.fonts.ready;
    const rect = (selector: string) => {
      const { x, y, width, height } = document.querySelector(selector)!.getBoundingClientRect();
      return [x, y, width, height].map(Math.round);
    };
    const strip = document.querySelector('.land-stage .land-strip')!;
    return {
      caseLine: rect('.land-case'),
      trigger: [document.querySelector('.case-picker-trigger')!.textContent, rect('.case-picker-trigger')],
      date: [document.querySelector('.land-case time')!.textContent, rect('.land-case time')],
      context: [document.querySelector('.land-context')!.textContent, rect('.land-context')],
      answer: [document.querySelector('h1')!.textContent, rect('h1')],
      stage: rect('.land-stage'),
      strip: rect('.land-stage .land-strip'),
      columns: getComputedStyle(strip).gridTemplateColumns,
      segments: [...strip.querySelectorAll('[data-segment]')].map((segment) =>
        [segment.getAttribute('data-segment'), segment.getAttribute('data-pattern'), segment.getAttribute('data-segment-owners')]),
    };
  });
}

test('the first byte draws the bar the app draws, where the app draws it', async ({ browser, baseURL, viewport, page }) => {
  // The app's scripts never arrive, as on a slow link: the page is the prerendered HTML and CSS.
  const context = await browser.newContext({ baseURL, viewport });
  await context.route(/\.(js|mjs|wasm)(\?|$)/, (route) => route.abort());
  try {
    const before = await context.newPage();
    await before.goto('./');
    await expect(before.locator('#engine-status').getByRole('status')).toHaveText('Checking in this tab');
    await expect(before.getByRole('button', { name: 'Reed v. Norman (Ga. 1924)' })).toBeDisabled();
    await expect(before.locator('.land-context')).toHaveText('J. J. Reed died in 1898 or 1899 with no will.');
    const prerendered = await firstScreen(before);
    expect(prerendered.segments).toHaveLength(8);
    // The room kept for the Replay and One hop rows is empty: nothing in it to see, reach or read.
    for (const reserve of await before.locator('.prerender-reserve').all()) {
      await expect(reserve).toHaveCSS('visibility', 'hidden');
      await expect(reserve).toHaveAttribute('aria-hidden', 'true');
    }
    await expect(before.locator('.prerender-reserve :is(a, button, input, select, [tabindex])')).toHaveCount(0);

    await page.goto('./');
    await expectReady(page);
    await expect(page.locator('.prerender-strip')).toHaveCount(0);
    await expect(page.locator('.one-hop-teaser')).toBeVisible();
    await expect(page.getByRole('button', { name: 'Reed v. Norman (Ga. 1924)' })).toBeEnabled();
    expect(await firstScreen(page)).toEqual(prerendered);
  } finally {
    await context.close();
  }
});

// The prerendered page is Reed's land on its latest date and nothing else: on another page,
// family or date it is taken down as soon as the script runs, even if the engine never starts.
test('the prerendered Reed bar never stands in for another page', async ({ page }) => {
  await page.route('**/build.json', (route) => route.abort());
  // A fresh load each time: a goto that only changes the hash would keep the last page's DOM.
  const load = async (hash: string) => {
    await page.goto('about:blank');
    await page.goto(`./${hash}`);
  };
  for (const hash of ['#/check', '#/judge', '#/worksheet', '#/?family=roach-v-roach', '#/?asof=1899-12-31', '#/?start=own',
    '#/owner/jc-reed']) {
    await load(hash);
    await expect(page.locator('#engine-status').getByRole('status')).toHaveText('Did not verify');
    await expect(page.locator('.prerender-strip'), hash).toHaveCount(0);
    await expect(page.locator('.land-context'), hash).toHaveCount(0);
    await expect(page.getByText('8 owners. Smallest share 1/40.'), hash).toHaveCount(0);
  }
  // On Reed's land itself the prerendered answer and bar stay, as they did before, whatever other
  // parameter the link carries.
  for (const hash of ['#/', '#/?family=reed-v-norman&asof=1920-12-31', '#/?utm_source=demo']) {
    await load(hash);
    await expect(page.locator('#engine-status').getByRole('status')).toHaveText('Did not verify');
    await expect(page.locator('.prerender-strip [data-segment]'), hash).toHaveCount(8);
  }
  // Leaving the land before the app takes over takes the bar down; coming back puts it back.
  await page.evaluate(() => { location.hash = '#/check'; });
  await expect(page.locator('.prerender-strip')).toHaveCount(0);
  await page.evaluate(() => { location.hash = '#/'; });
  await expect(page.locator('.prerender-strip [data-segment]')).toHaveCount(8);
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('8 owners. Smallest share 1/40.');
});

test('focus on the prerendered court chip moves to the new heading when the app takes over', async ({ page }) => {
  let release = () => {};
  const gate = new Promise<void>((resolve) => { release = resolve; });
  await page.route('**/build.json', async (route) => { await gate; await route.continue(); });
  await page.goto('./');
  const chip = page.locator('.court-chip:visible');
  await chip.focus();
  await expect(chip).toBeFocused();
  release();
  await expectReady(page);
  await expect(page.locator('h1')).toBeFocused();
});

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
    expect(await firstScreen(page)).toEqual(prerendered);
  } finally {
    await context.close();
  }
});

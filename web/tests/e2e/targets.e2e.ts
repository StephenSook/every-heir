import { expect, test, type Page } from '@playwright/test';
import { expectReady } from './privacy';

// Every control that is not a link inside a sentence must be at least 24px each way (WCAG 2.5.8),
// measured, so a page cannot pass because one machine's fonts happen to set its text taller.
// Returns each control it measured and each one under 24px.
async function measure(page: Page) {
  return page.evaluate(() => {
    const controls = document.querySelectorAll<HTMLElement>(
      'a[href], button, summary, select, textarea, input:not([type="hidden"]), [role="tab"]');
    const measured: string[] = [];
    const small: string[] = [];
    for (const control of controls) {
      const box = control.getBoundingClientRect();
      if (!box.width || !box.height || control.closest('[aria-hidden="true"], [hidden], dialog:not([open])')) continue;
      if (getComputedStyle(control).visibility === 'hidden') continue;
      // A link inside a sentence is exempt: text of the sentence sits right beside it.
      const sentence = [...(control.parentElement?.childNodes ?? [])]
        .some((node) => node.nodeType === Node.TEXT_NODE && node.textContent!.trim() !== '');
      if (control.matches('a') && getComputedStyle(control).display === 'inline' && sentence) continue;
      const html = control.outerHTML;
      measured.push(html);
      if (box.height < 24 || box.width < 24) small.push(`${html.slice(0, 90)} ${box.width.toFixed(1)}x${box.height.toFixed(1)}`);
    }
    return { measured, small };
  });
}

// Each page waits for the controls this test must reach, and names the links it must measure.
const pages: { label: string; route: string; ready: (page: Page) => Promise<void>; required: string[] }[] = [
  { label: 'land', route: './', ready: expectReady, required: ['Edit family'] },
  { label: 'judge', route: './#/judge', required: ['href="#/?start=own"', 'href="#/owner/jc-reed'], ready: async (page) => {
    await expectReady(page);
    // The first question has run: its owner links are on screen and Stop is gone.
    await expect(page.getByRole('region', { name: 'Results', exact: true }).getByRole('status')).toHaveText('8 rows shown.');
  } },
  { label: 'check', route: './#/check', required: ['Open on the land', 'download="holdings.cypher"', 'download="every-heir.rl"'],
    ready: async (page) => {
      await expectReady(page);
      await page.getByText('Compare court figures', { exact: true }).click();
      await expect(page.getByRole('link', { name: 'Open on the land' }).first()).toBeVisible();
    } },
  { label: 'unknown family', route: './#/?family=no-such-family', required: ['Back to Reed'], ready: async (page) => {
    await expect(page.getByRole('link', { name: 'Back to Reed' })).toBeVisible();
  } },
];

for (const { label, route, ready, required } of pages) {
  test(`every standalone control on the ${label} page is at least 24px each way`, async ({ page }) => {
    await page.goto(route);
    await ready(page);
    const { measured, small } = await measure(page);
    for (const part of required) expect(measured.some((html) => html.includes(part)), part).toBe(true);
    expect(small).toEqual([]);
  });
}

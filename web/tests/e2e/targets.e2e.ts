import { expect, test, type Page } from '@playwright/test';
import { expectAccessibleFromTop, expectReady } from './privacy';

// The controls these checks walk: every one on screen that a person can press or type in.
const controlSelector = 'a[href], button, summary, select, textarea, input:not([type="hidden"]), [role="tab"]';

// Every control that is not a link inside a sentence must be at least 24px each way (WCAG 2.5.8),
// measured, so a page cannot pass because one machine's fonts happen to set its text taller.
// Returns each control it measured and each one under 24px.
async function measure(page: Page) {
  return page.evaluate((selector) => {
    const controls = document.querySelectorAll<HTMLElement>(selector);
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
  }, controlSelector);
}

// The overlap and header checks also walk anything the keyboard can reach, such as the results
// table's scroll box.
const reachSelector = `${controlSelector}, [tabindex]:not([tabindex="-1"])`;

// With the page at the top, pairs of controls whose boxes overlap (a control inside another, like
// a link in a summary, does not count). A link that wraps is its line boxes, not the rectangle
// around them, so the empty corner beside a wrapped line is not counted as part of it.
async function overlaps(page: Page) {
  return page.evaluate((selector) => {
    window.scrollTo({ top: 0, behavior: 'instant' });
    // A control inside a closed details is laid out when measured but not drawn: checkVisibility
    // leaves it out.
    const controls = [...document.querySelectorAll<HTMLElement>(selector)].filter((control) => {
      const box = control.getBoundingClientRect();
      return box.width && box.height && control.checkVisibility({ visibilityProperty: true })
        && !control.closest('[aria-hidden="true"], [hidden], dialog:not([open])');
    });
    const fragments = controls.map((control) => [...control.getClientRects()].filter((box) => box.width && box.height));
    const found: string[] = [];
    controls.forEach((a, i) => controls.slice(i + 1).forEach((b, k) => {
      if (a.contains(b) || b.contains(a)) return;
      const hit = fragments[i].some((x) => fragments[i + 1 + k].some((y) =>
        Math.min(x.right, y.right) - Math.max(x.left, y.left) > 0.5 && Math.min(x.bottom, y.bottom) - Math.max(x.top, y.top) > 0.5));
      if (hit) found.push(`${a.outerHTML.slice(0, 60)} | ${b.outerHTML.slice(0, 60)}`);
    }));
    return found;
  }, reachSelector);
}

// Each control in turn scrolled to the top of the view, the worst place a link to it, find in page
// or the keyboard can bring it (the page's scroll-padding keeps it below the sticky header). On
// each of its line boxes, at the centre and 2px in from each corner (kept inside the view), the
// topmost element must be the control or inside it: nothing, the header included, may sit on top,
// and a point that hits nothing means the control never came into view. Returns each control it
// reached clear, each one something covered, and each one it could not reach.
async function coveredAtTop(page: Page) {
  return page.evaluate((selector) => {
    const reached: string[] = [];
    const covered: string[] = [];
    for (const control of document.querySelectorAll<HTMLElement>(selector)) {
      const before = control.getBoundingClientRect();
      if (!before.width || !before.height || !control.checkVisibility({ visibilityProperty: true })
        || control.closest('[aria-hidden="true"], [hidden], dialog:not([open])')) continue;
      control.scrollIntoView({ block: 'start', inline: 'nearest', behavior: 'instant' });
      const html = control.outerHTML;
      const clamp = (value: number, max: number) => Math.min(Math.max(value, 0), max - 1);
      const points = [...control.getClientRects()].filter((box) => box.width && box.height).flatMap((box) => {
        const inset = Math.min(2, box.width / 2, box.height / 2);
        return [[box.left + box.width / 2, box.top + box.height / 2], [box.left + inset, box.top + inset],
          [box.right - inset, box.top + inset], [box.left + inset, box.bottom - inset], [box.right - inset, box.bottom - inset]]
          .map(([x, y]) => [clamp(x, innerWidth), clamp(y, innerHeight)]);
      });
      const hits = points.map(([x, y]) => document.elementFromPoint(x, y));
      const over = hits.find((top) => top && !control.contains(top));
      if (!points.length || hits.some((top) => !top)) covered.push(`${html.slice(0, 70)} never in view`);
      else if (over) covered.push(`${html.slice(0, 70)} under ${over.outerHTML.slice(0, 50)}`);
      else reached.push(html);
    }
    window.scrollTo({ top: 0, behavior: 'instant' });
    return { reached, covered };
  }, reachSelector);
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

  test(`no two controls on the ${label} page overlap, and none is under the header when scrolled to`, async ({ page }) => {
    await page.emulateMedia({ reducedMotion: 'reduce' });
    await page.goto(route);
    await ready(page);
    expect(await overlaps(page)).toEqual([]);
    const { reached, covered } = await coveredAtTop(page);
    expect(covered).toEqual([]);
    for (const part of required) expect(reached.some((html) => html.includes(part)), part).toBe(true);
  });
}

// The Judge page as the Ask test leaves it: About this query opened, which scrolls the page. Each
// control scrolled to from there still lands clear of the sticky header.
test('the judge page with About this query open keeps every control clear of the header', async ({ page }, testInfo) => {
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.goto('./#/judge');
  await pages[1].ready(page);
  await page.locator('details.ask-about').getByText('About this query', { exact: true }).click();
  await expect(page.locator('details.ask-about')).toHaveAttribute('open', '');
  expect(await overlaps(page)).toEqual([]);
  const { reached, covered } = await coveredAtTop(page);
  expect(covered).toEqual([]);
  // The Judge page's own links, the results table's scroll box and About itself were each reached.
  for (const part of [...pages[1].required, 'tabindex="0"', 'About this query']) {
    expect(reached.some((html) => html.includes(part)), part).toBe(true);
  }
  await expectAccessibleFromTop(page, testInfo);
});

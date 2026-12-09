import { expect, test, type Page } from '@playwright/test';
import { expectAccessibleFromTop, expectReady } from './privacy';

test.skip(({ viewport }) => (viewport?.width ?? 0) > 899, 'The phone projects cover all three browsers.');

const routes = [
  ['', '[data-holdings-asof]'],
  ['#/owner/jc-reed?asof=1920-12-31', '[data-share-path]'],
  ['#/check', '[data-court-block]'],
  ['#/judge', '.judge-steps'],
  ['#/worksheet', '[data-worksheet]'],
  ['#/worksheet?date=today', '[data-worksheet] .worksheet-shares'],
] as const;

test('no_horizontal_scroll_on_any_route', async ({ page }) => {
  for (const width of [320, 390, 899]) {
    await page.setViewportSize({ width, height: 844 });
    for (const [hash, selector] of routes) {
      await page.goto(`./${hash}`);
      await expectReady(page);
      await expect(page.locator(selector).first()).toBeVisible();
      if (hash === '#/check') {
        await page.getByText('Last lines of everyheir check-opinions', { exact: true }).click();
        await page.getByText('Compare court figures', { exact: true }).click();
      }
      if (hash.startsWith('#/owner/')) {
        await page.getByText('How the graph worked this out', { exact: true }).click();
      }
      const measured = await page.evaluate(() => {
        const root = document.documentElement;
        const sheet = document.querySelector('dialog[open]');
        return {
          viewport: root.clientWidth, page: root.scrollWidth,
          sheet: sheet ? sheet.scrollWidth - sheet.clientWidth : 0,
        };
      });
      expect(measured, `${width}px ${hash || 'Land'}`).toEqual({ viewport: width, page: width, sheet: 0 });
    }
  }
});

function smallTargets(page: Page, selector: string) {
  return page.locator(selector).evaluateAll((elements) => elements.flatMap((element) => {
    if (!element.checkVisibility() || element.closest('nav[hidden], [inert], dialog:not([open])')) return [];
    const box = element.getBoundingClientRect();
    if (box.height === 0 || box.width === 0 || Math.round(box.height * 100) >= 4400 && Math.round(box.width * 100) >= 4400) return [];
    return [{ name: element.getAttribute('aria-label') ?? element.getAttribute('name') ?? element.textContent?.trim(), width: box.width, height: box.height }];
  }));
}

test('targets_are_44px', async ({ page }) => {
  const controls = 'button, input, select, summary, a[href]';
  for (const [hash, selector] of routes) {
    await page.goto(`./${hash}`);
    await expectReady(page);
    await expect(page.locator(selector).first()).toBeVisible();
    if (hash.startsWith('#/owner/')) await page.getByText('How the graph worked this out', { exact: true }).click();
    if (hash === '#/check') await page.getByText('Compare court figures', { exact: true }).click();
    expect(await smallTargets(page, controls), hash || 'Land').toEqual([]);
  }

  await page.goto('./');
  await expectReady(page);
  for (const [button, dialog] of [['Edit family', 'Edit family'], ['Whose signature', 'Whose signature'], ['Menu', 'Menu']]) {
    await page.getByRole('button', { name: button === 'Whose signature' ? /^Whose signature \(\d+\)$/ : button, exact: true }).click();
    const sheet = page.getByRole('dialog', { name: dialog === 'Whose signature' ? /^Whose signature \(\d+\)$/ : dialog });
    await expect(sheet).toBeVisible();
    const inSheet = 'dialog[open] :is(button, input, select, summary, a[href])';
    expect(await smallTargets(page, inSheet), dialog).toEqual([]);
    if (dialog === 'Edit family') {
      await sheet.getByRole('tab', { name: 'Change a date' }).click();
      expect(await smallTargets(page, inSheet), 'Change a date').toEqual([]);
    }
    await page.keyboard.press('Escape');
    await expect(sheet).toBeHidden();
  }
});

test('bar_sticks_under_header', async ({ page }, testInfo) => {
  await page.goto('./');
  await expectReady(page);
  for (const width of [390, 899]) {
    await page.setViewportSize({ width, height: 844 });
    const bar = page.locator('.land-stage');
    await expect(bar).toHaveCSS('position', 'sticky');
    await page.evaluate(() => window.scrollTo(0, 700));
    await expect.poll(() => page.evaluate(() => scrollY)).toBeGreaterThan(600);
    const bounds = await page.evaluate(() => ({
      header: document.querySelector('.site-header')!.getBoundingClientRect().bottom,
      bar: document.querySelector('.land-stage')!.getBoundingClientRect().top,
    }));
    expect(bounds.bar).toBeCloseTo(bounds.header, 0);
  }
  await expectAccessibleFromTop(page, testInfo);
});

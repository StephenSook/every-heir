import { expect, test, type Page } from '@playwright/test';
import { expectAccessibleFromTop, expectReady } from './privacy';

async function openPlayback(page: Page) {
  await page.goto('./#/?asof=1920-12-31');
  await expectReady(page);
  await page.locator('[data-owner="jc-reed"]').getByRole('button').click();
  const panel = page.getByRole('dialog', { name: 'J. C. Reed', exact: true });
  await expect(panel.locator('[data-path-sum]')).toHaveText('1/2 + 1/8 = 5/8');
  await expect(panel.locator('[data-path-step] [data-quote-key]')).toHaveCount(3);
  const summary = panel.getByText('How the graph worked this out', { exact: true });
  await summary.click();
  const player = panel.locator('.path-playback');
  await expect(player.getByRole('button', { name: 'Play', exact: true })).toBeVisible();
  // Relate's PROFILE of the read arrives from the worker; wait for it so the panel holds its size.
  await expect(player.locator('[data-playback-plan] pre')).toBeVisible();
  return { panel, player, summary };
}

test('plays each transfer and ends with the sum and both statute lines', async ({ page, browserName }, testInfo) => {
  const errors: string[] = [];
  page.on('pageerror', (error) => errors.push(error.message));
  await page.emulateMedia({ reducedMotion: 'no-preference' });
  const { panel, player, summary } = await openPlayback(page);
  const play = player.getByRole('button', { name: 'Play', exact: true });
  const pause = player.getByRole('button', { name: 'Pause', exact: true });
  const active = player.locator('[data-diamond-edge][data-highlighted]');
  const equation = player.locator('.path-playback-frame:not([data-inactive]) strong');
  const live = player.locator('[aria-live="polite"]');
  const statutes = player.locator('[data-playback-statute]');
  const litRow = player.locator('[data-playback-plan] [data-highlighted]');

  await page.evaluate(() => document.fonts.ready.then(() => undefined));
  function drawingSize() {
    return panel.evaluate((dialog) => {
      const svg = dialog.querySelector('svg[data-share-diamond]')!;
      const { top, width, height } = svg.getBoundingClientRect();
      // Tenths of a pixel: Firefox can report the same position 0.0001 px apart between frames.
      return [top - dialog.getBoundingClientRect().top + dialog.scrollTop, width, height, dialog.scrollHeight]
        .map((value) => Math.round(value * 10) / 10);
    });
  }
  const before = await drawingSize();
  await expect(panel.locator('svg[data-share-diamond]')).toHaveCount(1);
  await expect(active).toHaveCount(0);
  // Before a hop plays, the lit plan row is the HELD lookup that starts each line.
  await expect(litRow).toHaveCount(1);
  await expect(litRow).toHaveAttribute('data-plan-role', 'start');
  await expect(litRow).toContainText(':HELD');
  await play.click();
  await expect(active).toHaveAttribute('data-diamond-edge', 'jj-reed jc-reed');
  await expect(equation).toHaveText('1 × 1/2 = 1/2');
  await expect(litRow).toHaveCount(1);
  await expect(litRow).toHaveAttribute('data-plan-role', 'hop');
  await expect(litRow).toContainText(':PASSED_TO');
  await pause.click();
  await page.evaluate(() => new Promise((resolve) => setTimeout(resolve, 1_000)));
  await expect(active).toHaveAttribute('data-diamond-edge', 'jj-reed jc-reed');

  await play.click();
  await expect(active).toHaveAttribute('data-diamond-edge', 'jj-reed rachel-norman-reed');
  await expect(player.locator('[data-playback-statute][data-highlighted] a')).toHaveText('Code of 1863 § 2452(3)');
  await expect(active).toHaveAttribute('data-diamond-edge', 'rachel-norman-reed jc-reed');
  await expect(equation).toHaveText('1 × 1/2 × 1/4 = 1/8');
  await expect(live).toHaveText('Line 2. Rachel Norman Reed died in 1920. J. C. Reed took 1/4 of that share. Running total 1/8.');
  await expect(equation).toHaveText('1/2 + 1/8 = 5/8');
  await expect(live).toHaveText('1/2 plus 1/8 equals 5/8.');
  await expect(active).toHaveCount(3);
  await expect(litRow).toHaveAttribute('data-plan-role', 'sum');
  await expect(litRow).toContainText('EagerAggregation');
  await expect(play).toBeVisible();
  await expect(statutes.locator('a')).toHaveText(['Code of 1863 § 2452(4)', 'Code of 1863 § 2452(3)']);
  await expect(statutes.nth(0).locator('blockquote')).toBeVisible();
  await expect(statutes.nth(1).locator('blockquote')).toBeVisible();
  expect(await drawingSize()).toEqual(before);
  expect(await panel.evaluate((dialog) => dialog.scrollWidth - dialog.clientWidth)).toBe(0);
  expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBe(0);
  expect(errors).toEqual([]);
  if (browserName === 'chromium') await expectAccessibleFromTop(page, testInfo);

  await summary.click();
  await expect(player).toHaveCount(0);
  await expect(panel.locator('svg[data-share-diamond]')).toBeVisible();
  await summary.click();
  await expect(active).toHaveCount(0);
});

test('reduced motion advances one step per press and supports keyboard controls', async ({ page, browserName }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' });
  const { player, summary } = await openPlayback(page);
  const play = player.getByRole('button', { name: 'Play', exact: true });
  const previous = player.getByRole('button', { name: 'Previous step' });
  const next = player.getByRole('button', { name: 'Next step' });
  const restart = player.getByRole('button', { name: 'Restart', exact: true });
  const active = player.locator('[data-diamond-edge][data-highlighted]');

  // WebKit skips buttons with Tab under its default keyboard navigation setting.
  if (browserName === 'webkit') await play.focus();
  else {
    await summary.focus();
    await page.keyboard.press('Tab');
  }
  await expect(play).toBeFocused();
  // The keyboard focus ring shows after Tab. WebKit's buttons were focused by script above, which
  // doesn't show it, so the ring is checked where Tab reached the button.
  if (browserName !== 'webkit') await expect(play).toHaveCSS('outline-width', '2px');
  await page.keyboard.press('Enter');
  await expect(active).toHaveAttribute('data-diamond-edge', 'jj-reed jc-reed');
  await expect(active.locator('polyline')).toHaveCSS('transition-duration', '0s');
  await page.evaluate(() => new Promise((resolve) => setTimeout(resolve, 1_000)));
  await expect(active).toHaveAttribute('data-diamond-edge', 'jj-reed jc-reed');
  await page.keyboard.press('Enter');
  await expect(active).toHaveAttribute('data-diamond-edge', 'jj-reed rachel-norman-reed');

  await previous.press('Space');
  await expect(active).toHaveAttribute('data-diamond-edge', 'jj-reed jc-reed');
  await next.press('Enter');
  await expect(active).toHaveAttribute('data-diamond-edge', 'jj-reed rachel-norman-reed');
  await restart.press('Enter');
  await expect(active).toHaveCount(0);
  await expect(previous).toHaveAttribute('aria-disabled', 'true');
});

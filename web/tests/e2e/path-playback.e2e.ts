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
  // Not by color alone: the lit row is the current step and carries a text marker.
  await expect(litRow).toHaveAttribute('aria-current', 'step');
  await expect(litRow.locator('.plan-marker')).toHaveText('> ');
  await expect(player.locator('[data-playback-plan] [aria-current]')).toHaveCount(1);
  await pause.click();
  await page.evaluate(() => new Promise((resolve) => setTimeout(resolve, 1_000)));
  await expect(active).toHaveAttribute('data-diamond-edge', 'jj-reed jc-reed');

  await play.click();
  await expect(active).toHaveAttribute('data-diamond-edge', 'jj-reed rachel-norman-reed');
  await expect(player.locator('[data-playback-statute][data-highlighted] a')).toHaveText('Code of 1863 § 2452(3)');
  await expect(active).toHaveAttribute('data-diamond-edge', 'rachel-norman-reed jc-reed');
  await expect(equation).toHaveText('1 × 1/2 × 1/4 = 1/8');
  await expect(live).toHaveText('Line 2. Rachel Norman Reed died in 1920. J. C. Reed took 1/4 of that share. Running total 1/8.'
    + ' Lit plan row: Expand, the PASSED_TO walk.');
  await expect(equation).toHaveText('1/2 + 1/8 = 5/8');
  await expect(live).toHaveText("1/2 plus 1/8 equals 5/8. Lit plan row: Projection, the step that adds the owner's lines.");
  await expect(active).toHaveCount(3);
  // The addition is the projection right above the aggregation that grouped the lines.
  await expect(litRow).toHaveAttribute('data-plan-role', 'sum');
  await expect(litRow).toContainText('Projection');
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

// The plan read can arrive after Play starts. Hold the page's hood request to the worker, play a hop,
// then let it through: the plan must light that hop, never the start row. A reopened player waits for
// its own read and never lights the last opening's plan.
test('a plan that arrives during a hop lights that hop, and a reopened player waits for its own read', async ({ page }) => {
  await page.addInitScript(() => {
    const post = Worker.prototype.postMessage;
    const held: (() => void)[] = [];
    const control = window as unknown as { holdPlan: boolean; releasePlan: () => void };
    control.holdPlan = true;
    control.releasePlan = () => {
      control.holdPlan = false;
      for (const send of held.splice(0)) send();
    };
    Worker.prototype.postMessage = function (this: Worker, ...args: unknown[]) {
      const [message] = args as [{ kind?: string } | undefined];
      if (control.holdPlan && message?.kind === 'hood') {
        held.push(() => (post as (...rest: unknown[]) => void).apply(this, args));
        return;
      }
      return (post as (...rest: unknown[]) => void).apply(this, args);
    } as Worker['postMessage'];
  });
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.goto('./#/?asof=1920-12-31');
  await expectReady(page);
  await page.locator('[data-owner="jc-reed"]').getByRole('button').click();
  const panel = page.getByRole('dialog', { name: 'J. C. Reed', exact: true });
  const summary = panel.getByText('How the graph worked this out', { exact: true });
  await summary.click();
  const player = panel.locator('.path-playback');
  const plan = player.locator('[data-playback-plan]');
  const litRow = plan.locator('[data-highlighted]');
  const play = player.getByRole('button', { name: 'Play', exact: true });
  await expect(play).toBeVisible();
  await expect(plan).toHaveCount(0);
  await play.click();
  await expect(player.locator('[data-diamond-edge][data-highlighted]')).toHaveAttribute('data-diamond-edge', 'jj-reed jc-reed');
  await expect(plan).toHaveCount(0);
  await page.evaluate(() => (window as unknown as { releasePlan: () => void }).releasePlan());
  await expect(litRow).toHaveCount(1);
  await expect(litRow).toHaveAttribute('data-plan-role', 'hop');
  await expect(plan.locator('[data-plan-role="start"][data-highlighted]')).toHaveCount(0);

  await page.evaluate(() => { (window as unknown as { holdPlan: boolean }).holdPlan = true; });
  await summary.click();
  await expect(player).toHaveCount(0);
  await summary.click();
  await expect(play).toBeVisible();
  // Held again: nothing from the first opening lights.
  await page.evaluate(() => new Promise((resolve) => setTimeout(resolve, 500)));
  await expect(plan).toHaveCount(0);
  await page.evaluate(() => (window as unknown as { releasePlan: () => void }).releasePlan());
  await expect(litRow).toHaveAttribute('data-plan-role', 'start');
});

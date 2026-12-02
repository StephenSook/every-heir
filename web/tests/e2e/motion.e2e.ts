import { expect, test, type Page } from '@playwright/test';
import { expectAccessible, expectReady } from './privacy';

function layout(page: Page) {
  return page.locator('.land-strip').first().evaluate((strip) => {
    const origin = strip.getBoundingClientRect().left;
    return Array.from(strip.querySelectorAll(':scope > [data-segment]'), (segment) => {
      const rect = segment.getBoundingClientRect();
      const style = getComputedStyle(segment);
      return {
        kind: segment.getAttribute('data-segment'), x: rect.left - origin, width: rect.width,
        background: style.background, shadow: style.boxShadow, visibility: style.visibility,
      };
    });
  });
}

async function beforeCrossing(page: Page) {
  await page.goto('./');
  await expectReady(page);
  const baseline = await layout(page);
  expect(baseline.length).toBeGreaterThan(2);
  const slider = page.getByRole('slider', { name: 'Year' });
  await slider.press('ArrowLeft');
  await expect(page.locator('[data-holdings-asof="1919-12-31"]')).toBeVisible();
  return { slider, baseline };
}

test('crossing_1920_ends_in_final_layout_within_1500ms', async ({ page }, testInfo) => {
  const { slider, baseline } = await beforeCrossing(page);
  const trace = await page.evaluateHandle(() => {
    const state = { start: 0, end: 0, stages: [] as string[], crack: false, slide: false, join: false, lines: false };
    const observer = new MutationObserver(() => {
      const motion = document.querySelector<HTMLElement>('.land-motion');
      const phase = motion?.dataset.phase;
      if (phase) state.stages.push(phase);
      if (phase === 'crack') state.crack = !!motion?.querySelector('canvas');
      if (phase === 'slide') state.slide = (motion?.querySelectorAll('[data-piece]').length ?? 0) > 2;
      if (phase === 'join') {
        state.join = !!motion?.querySelector('[data-join-owner="jc-reed"]');
        state.lines ||= ['jj-reed', 'rachel-norman-reed', 'jc-reed'].every((owner) =>
          !!document.querySelector(`[data-person="${owner}"][data-replay-line]`));
      }
      if (!phase && state.stages.includes('join')) {
        state.end = performance.now();
        observer.disconnect();
      }
    });
    observer.observe(document.querySelector('#land')!, {
      subtree: true, attributes: true, attributeFilter: ['data-phase', 'data-replay-line'],
    });
    document.querySelector('input[type="range"]')!.addEventListener('input', () => { state.start = performance.now(); }, { once: true });
    return state;
  });
  await slider.press('ArrowRight');
  await expect(page.locator('[data-holdings-asof="1920-12-31"]')).toBeVisible();
  await expect.poll(() => trace.evaluate(({ end }) => end), { timeout: 1800, intervals: [50] }).toBeGreaterThan(0);
  const result = await trace.jsonValue();
  expect([...new Set(result.stages)]).toEqual(['crack', 'slide', 'join']);
  expect([result.crack, result.slide, result.join, result.lines]).toEqual([true, true, true, true]);
  expect(result.start).toBeGreaterThan(0);
  expect(result.end - result.start).toBeLessThanOrEqual(1500);
  expect(await layout(page)).toEqual(baseline);
  await expect(page.getByRole('heading', { level: 1 })).toContainText('8 owners');
  await expectAccessible(page, testInfo);

  await slider.press('ArrowLeft');
  await expect(page.locator('[data-holdings-asof="1919-12-31"]')).toBeVisible();
  await slider.press('ArrowRight');
  await expect(page.locator('.land-motion[data-phase="crack"]')).toHaveCount(1);
  await slider.press('ArrowLeft');
  await expect(page.locator('[data-holdings-asof="1919-12-31"]')).toBeVisible();
  await expect(page.locator('.land-motion[data-phase]')).toHaveCount(0);
});

test('reduced_motion_shows_final_at_once', async ({ page }, testInfo) => {
  await page.emulateMedia({ reducedMotion: 'reduce' });
  const { slider, baseline } = await beforeCrossing(page);
  const phases = await page.evaluateHandle(() => {
    const seen: (string | null)[] = [];
    const observer = new MutationObserver((records) => {
      for (const { target, oldValue } of records) seen.push(oldValue, (target as Element).getAttribute('data-phase'));
    });
    observer.observe(document.querySelector('#land')!, {
      subtree: true, attributes: true, attributeOldValue: true, attributeFilter: ['data-phase'],
    });
    return seen;
  });
  await slider.press('ArrowRight');
  await expect(page.locator('[data-holdings-asof="1920-12-31"]')).toBeVisible();
  expect(await layout(page)).toEqual(baseline);
  expect(await phases.jsonValue()).toEqual([]);
  await expect(page.locator('.land-motion canvas')).toHaveCount(0);
  await expectAccessible(page, testInfo);
});

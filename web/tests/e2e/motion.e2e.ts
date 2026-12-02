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
    document.querySelector('input[type="range"]')!.addEventListener('keydown', () => { state.start = performance.now(); }, { once: true });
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

test('every_land_answer_agrees_through_the_1920_crossing', async ({ page }) => {
  const { slider } = await beforeCrossing(page);
  await page.getByText('Whose signature', { exact: true }).click();
  await expect(page.locator('.signature-table tbody tr').first()).toBeVisible();

  const samples = await page.evaluate(async () => {
    const frames: { phase: string; date: string; answer: string; year: string; thumb: string; barDate: string;
      bar: string[]; cards: string[]; signatures: string[]; signatureDate: string }[] = [];
    const sample = () => {
      const input = document.querySelector<HTMLInputElement>('.date-slider input')!;
      const text = (selector: string) => document.querySelector(selector)?.textContent?.trim() ?? '';
      const shares = (selector: string, read: (item: Element) => string) =>
        [...document.querySelectorAll(selector)].map(read).sort();
      frames.push({
        phase: document.querySelector('.land-motion')?.getAttribute('data-phase') ?? '',
        date: document.querySelector('.land-case time')!.getAttribute('datetime')!,
        answer: text('#land h1'), year: text('.date-slider label strong'), thumb: input.value,
        barDate: document.querySelector('[data-holdings-asof]')!.getAttribute('data-holdings-asof')!,
        bar: shares('.land-owners li', (item) =>
          `${item.querySelector('span')!.textContent} ${item.querySelector('strong')!.textContent}`),
        cards: shares('.family [data-person]:has(strong)', (item) =>
          `${item.querySelector('span')!.textContent} ${item.querySelector('strong')!.textContent}`),
        signatures: shares('.signature-table tbody tr', (item) =>
          `${item.querySelector('th')!.textContent} ${item.querySelector('td')!.textContent}`),
        signatureDate: text('.signature-table caption'),
      });
    };
    sample();
    // The phone uses a modal signature sheet. Drive its background slider in the test
    // so we can observe the same open signature list across every animation frame.
    const input = document.querySelector<HTMLInputElement>('.date-slider input')!;
    input.value = '1920';
    input.dispatchEvent(new Event('input', { bubbles: true }));
    do {
      await new Promise(requestAnimationFrame);
      sample();
    } while (frames.length < 240 && (!frames.some(({ phase }) => phase === 'join') || frames.at(-1)!.phase));
    return frames;
  });
  const original = samples[0];
  const end = samples.at(-1)!;
  expect([...new Set(samples.map(({ phase }) => phase))]).toEqual(['', 'crack', 'slide', 'join']);
  expect(original.date).toBe('1919-12-31');
  expect(original.answer).toBe('2 owners. Smallest share 1/2.');
  expect(original.bar).toContain('J. C. Reed 1/2');
  expect(end.date).toBe('1920-12-31');
  expect(end.answer).toBe('8 owners. Smallest share 1/40.');
  expect(end.bar).toContain('J. C. Reed 5/8');
  for (const { phase, ...frame } of samples) {
    expect(frame.date, phase || frame.date).toBe(phase || frame.date === end.date ? end.date : original.date);
    expect(frame.answer).toBe(frame.date === end.date ? end.answer : original.answer);
    expect(frame.bar).toEqual(frame.date === end.date ? end.bar : original.bar);
    expect(frame.barDate).toBe(frame.date);
    expect(frame.year).toBe(frame.date.slice(0, 4));
    expect(frame.thumb).toBe(frame.year);
    expect(frame.cards).toEqual(frame.bar);
    expect(frame.signatures).toEqual(frame.bar);
    expect(frame.signatureDate).toBe(`Owners on December 31, ${frame.year}`);
  }
  if (await page.getByRole('dialog', { name: 'Whose signature' }).isVisible()) await page.keyboard.press('Escape');
  await slider.press('ArrowLeft');
  await expect(page.locator('[data-holdings-asof="1919-12-31"]')).toBeVisible();
});

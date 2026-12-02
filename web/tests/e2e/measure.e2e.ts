import { expect, test } from '@playwright/test';
import { expectAccessible, expectReady } from './privacy';

test('cold browser startup verifies the engine within 2500 ms', async ({ page, browserName }, testInfo) => {
  await page.addInitScript(() => {
    const observer = new MutationObserver(() => {
      const status = document.querySelector('#engine-status [role="status"]');
      if (!status?.textContent?.includes('Verified in this tab')) return;
      performance.mark('every-heir-verified');
      observer.disconnect();
    });
    observer.observe(document, { subtree: true, childList: true, characterData: true });
  });
  if (browserName === 'chromium') {
    await page.addInitScript(() => {
      const shifts: { value: number; sources: string[] }[] = [];
      Object.assign(window, { startupShifts: shifts });
      new PerformanceObserver((list) => {
        for (const entry of list.getEntries() as (PerformanceEntry & {
          value: number; hadRecentInput: boolean; sources: { node: Node | null }[];
        })[]) {
          if (!entry.hadRecentInput) shifts.push({
            value: entry.value,
            sources: entry.sources.map(({ node }) => (node instanceof Element
              ? `${node.tagName}.${node.className}` : node?.nodeName ?? 'detached')),
          });
        }
      }).observe({ type: 'layout-shift', buffered: true });
    });
  }
  const engineResponse = page.waitForResponse((response) =>
    /\/assets\/relate_bg-[^/]+\.wasm$/.test(new URL(response.url()).pathname));
  await page.goto('./');
  await expectReady(page);
  const engine = await engineResponse;
  expect(engine.ok()).toBe(true);
  expect(engine.fromServiceWorker()).toBe(false);
  const elapsed = await page.evaluate(() =>
    performance.getEntriesByName('every-heir-verified', 'mark')[0]?.startTime ?? null);
  const result = `${testInfo.project.name}: ${elapsed?.toFixed(1)} ms (cold local browser)`;
  console.log(result);
  await testInfo.attach('startup-timing', { body: result, contentType: 'text/plain' });
  expect(elapsed ?? 0).toBeGreaterThan(0);
  expect(elapsed ?? Infinity).toBeLessThanOrEqual(2500);
  if (browserName === 'chromium') {
    const shifts = await page.evaluate(async () => {
      await document.fonts.ready;
      await Promise.allSettled(document.getAnimations().map((animation) => animation.finished));
      return (window as unknown as { startupShifts: { value: number; sources: string[] }[] }).startupShifts;
    });
    const total = shifts.reduce((sum, shift) => sum + shift.value, 0);
    console.log(`${testInfo.project.name}: startup layout shift ${total.toFixed(4)}`);
    expect(total, JSON.stringify(shifts)).toBeLessThan(0.02);
  }
  await expectAccessible(page, testInfo);
});

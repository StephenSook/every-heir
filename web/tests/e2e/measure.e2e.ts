import { expect, test } from '@playwright/test';
import { expectAccessible, expectReady } from './privacy';

test('cold browser startup verifies the engine within 2500 ms', async ({ page }, testInfo) => {
  await page.addInitScript(() => {
    const observer = new MutationObserver(() => {
      const status = document.querySelector('#engine-status [role="status"]');
      if (!status?.textContent?.includes('Verified in this tab')) return;
      performance.mark('every-heir-verified');
      observer.disconnect();
    });
    observer.observe(document, { subtree: true, childList: true, characterData: true });
  });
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
  await expectAccessible(page, testInfo);
});

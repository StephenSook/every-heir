import { expect, test } from '@playwright/test';
import { expectAccessible, expectReady } from './privacy';

// The routes a judge opens first log no warning or error, and fetch the display font once. A font
// preload WebKit could not match made it download Phudu twice and warn that the preload went unused,
// a few seconds after load; without crossorigin, Chromium and Firefox did the same.
for (const route of ['./', './#/check', './#/worksheet']) {
  test(`${route} logs no warning or error and fetches the display font once`, async ({ page }, testInfo) => {
    const logged: string[] = [];
    page.on('pageerror', (error) => logged.push(`pageerror: ${error.message}`));
    page.on('console', (message) => {
      if (message.type() === 'warning' || message.type() === 'error') logged.push(`${message.type()}: ${message.text()}`);
    });
    const display: string[] = [];
    page.on('request', (request) => { if (request.url().includes('phudu-latin-700')) display.push(request.url()); });
    await page.goto(route);
    await expectReady(page);
    // WebKit warns about an unused preload a few seconds after the load event.
    await page.waitForTimeout(4_000);
    expect(logged).toEqual([]);
    expect(display).toHaveLength(1);
    await expectAccessible(page, testInfo);
  });
}

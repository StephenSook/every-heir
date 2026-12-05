import { readFileSync } from 'node:fs';
import { expect, test, type Page } from '@playwright/test';
import { parseExport } from '../../src/engine/verify';
import { expectAccessible, expectReady } from './privacy';

const family = parseExport(readFileSync(new URL('../../../data/export/reed-v-norman.json', import.meta.url), 'utf8'));
const rachel = family.facts.people.find(({ id }) => id === 'rachel-norman-reed')!;

// The clock in a time zone that is fixed for the dates used, so local midnight is known.
test.use({ timezoneId: 'America/New_York' });

// Opens today's worksheet on the evening of December 31, 1919, and records in the page any moment
// the January 1 heading stands over a shares table, which would be the evening's shares.
async function openOnTheEvening(page: Page) {
  expect(rachel.died_from).toBe('1920-01-01');
  await page.clock.install({ time: new Date('1919-12-31T23:59:00-05:00') });
  await page.goto('./#/worksheet?date=today');
  await expectReady(page);
  const sheet = page.locator('[data-worksheet]');
  await expect(sheet.getByText('As of December 31, 1919', { exact: true })).toBeVisible();
  await expect(sheet.getByRole('table', { name: 'Owner shares' }).locator('tbody tr')).toHaveCount(family.expected['1899-12-31'].length);
  await page.evaluate(() => {
    const record = window as unknown as { staleShares: boolean };
    record.staleShares = false;
    new MutationObserver(() => {
      const worksheet = document.querySelector('[data-worksheet]');
      const newDate = worksheet?.textContent?.includes('As of January 1, 1920');
      if (newDate && [...worksheet!.querySelectorAll('caption')].some(({ textContent }) => textContent === 'Owner shares')) {
        record.staleShares = true;
      }
    }).observe(document.body, { subtree: true, childList: true, characterData: true });
  });
  return sheet;
}

// Once the tab is on January 1 it reads the shares for it, which the unknown day of Rachel Norman
// Reed's 1920 death refuses, and the evening's shares never stood under the new date.
async function expectTheNewDate(page: Page, sheet: ReturnType<Page['locator']>) {
  await expect(sheet.getByText('As of January 1, 1920', { exact: true })).toBeVisible();
  await expect(sheet.locator('[data-holdings-asof]')).toHaveAttribute('data-holdings-asof', '1920-01-01');
  await expect(sheet.getByText(new RegExp(`^${rachel.name} died `))).toBeVisible();
  await expect(sheet.getByRole('table', { name: 'Owner shares' })).toHaveCount(0);
  expect(await page.evaluate(() => (window as unknown as { staleShares: boolean }).staleShares)).toBe(false);
}

test('the today worksheet moves to the new date at midnight and reads its shares again', async ({ page }, testInfo) => {
  const sheet = await openOnTheEvening(page);
  await page.clock.fastForward('02:00');
  await expectTheNewDate(page, sheet);
  await expectAccessible(page, testInfo);
});

// A clock set back after the page arms its midnight timer (as a move west does) makes the timer
// fire while it is still December 31; the page waits for the real midnight and moves then.
test('the today worksheet still moves at midnight when its timer fires early', async ({ page }) => {
  const sheet = await openOnTheEvening(page);
  await page.clock.setSystemTime(new Date('1919-12-31T23:00:00-05:00'));
  await page.clock.fastForward('02:00');
  await expect(sheet.getByText('As of December 31, 1919', { exact: true })).toBeVisible();
  await page.clock.fastForward('59:00');
  await expectTheNewDate(page, sheet);
});

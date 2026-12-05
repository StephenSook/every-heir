import { readFileSync } from 'node:fs';
import { expect, test } from '@playwright/test';
import { parseExport } from '../../src/engine/verify';
import { expectReady } from './privacy';

const family = parseExport(readFileSync(new URL('../../../data/export/reed-v-norman.json', import.meta.url), 'utf8'));
const rachel = family.facts.people.find(({ id }) => id === 'rachel-norman-reed')!;

// The clock in a time zone that is fixed for the dates used, so local midnight is known.
test.use({ timezoneId: 'America/New_York' });

// Rachel Norman Reed's death is recorded only as some day of 1920. Today's worksheet the evening
// before it can start shows the 1899 owners; once the tab passes midnight it moves to the new date
// and reads the shares for it, which the unknown day of her death refuses.
test('the today worksheet moves to the new date at midnight and reads its shares again', async ({ page }) => {
  expect(rachel.died_from).toBe('1920-01-01');
  const owners = family.expected['1899-12-31'];
  await page.clock.install({ time: new Date('1919-12-31T23:59:00-05:00') });
  await page.goto('./#/worksheet?date=today');
  await expectReady(page);
  const sheet = page.locator('[data-worksheet]');
  await expect(sheet.getByText('As of December 31, 1919', { exact: true })).toBeVisible();
  await expect(sheet.getByRole('table', { name: 'Owner shares' }).locator('tbody tr')).toHaveCount(owners.length);

  await page.clock.fastForward('02:00');
  await expect(sheet.getByText('As of January 1, 1920', { exact: true })).toBeVisible();
  // The shares on screen are the ones read for the new date, not the evening's.
  await expect(sheet.getByRole('table', { name: 'Owner shares' })).toHaveCount(0);
  await expect(sheet.locator('[data-holdings-asof]')).toHaveAttribute('data-holdings-asof', '1920-01-01');
  await expect(sheet.getByText(new RegExp(`^${rachel.name} died `))).toBeVisible();
});

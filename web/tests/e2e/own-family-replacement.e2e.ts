import { expect, test } from '@playwright/test';
import { fillOwnFamily } from './own-family-fixture';
import { expectReady } from './privacy';

test('keeps family A and its worksheet after refusing overflowing family B', async ({ page }) => {
  await page.goto('./');
  await expectReady(page);
  const submit = page.getByRole('button', { name: 'Work out shares' });
  const { eligibility } = await fillOwnFamily(page, ' A');
  await eligibility.selectOption('yes');
  await submit.click();
  const tract = page.getByText('Home tract A', { exact: true });
  await expect(tract).toBeVisible();

  await fillOwnFamily(page, ' B', true);
  await submit.click();
  await expect(page.getByRole('alert')).toContainText('share_arithmetic_out_of_range');
  await expect(tract).toBeVisible();
  await page.getByRole('button', { name: 'Open worksheet' }).click();
  await expect(page.getByRole('heading', { name: 'Worksheet' })).toBeVisible();
  // Force a fresh worker read. The default worksheet can use the cached snapshot.
  await page.evaluate(() => { location.hash = '#/worksheet?date=today'; });
  const worksheet = page.locator('[data-worksheet]');
  await expect(worksheet.locator('time').first()).not.toHaveAttribute('datetime', '2010-05-01');
  await expect(worksheet.getByText('Home tract A', { exact: true })).toBeVisible();
  await expect(worksheet.getByRole('row', { name: /Child A.*1\/2/ })).toBeVisible();
  await expect(worksheet.getByRole('row', { name: /Spouse A.*1\/2/ })).toBeVisible();
});

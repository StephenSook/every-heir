import { expect, test } from '@playwright/test';
import { fillOwnFamily } from './own-family-fixture';
import { expectReady } from './privacy';

test('shows one header menu while replacing a private family', async ({ page }) => {
  await page.goto('./');
  await expectReady(page);
  const { eligibility } = await fillOwnFamily(page, ' A');
  await eligibility.selectOption('yes');
  await page.getByRole('button', { name: 'Work out shares' }).click();

  await page.getByRole('button', { name: 'Start another family', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Start another family', exact: true })).toBeVisible();
  await expect(page.getByText('Home tract A', { exact: true })).toBeVisible();

  const menu = page.getByRole('banner').getByRole('button', { name: 'Menu', exact: true });
  await expect(menu).toHaveCount(1);
  await menu.click();
  await expect(page.getByRole('dialog', { name: 'Menu' })).toBeVisible();
  await expect(page.locator('#command-search')).toHaveCount(1);
});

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

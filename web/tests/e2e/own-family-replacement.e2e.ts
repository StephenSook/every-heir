import { expect, test } from '@playwright/test';
import { fillOwnFamily } from './own-family-fixture';
import { expectAccessibleFromTop, expectReady } from './privacy';

test('start another family clears the family on screen and keeps one header menu', async ({ page }, testInfo) => {
  await page.goto('./');
  await expectReady(page);
  const { eligibility } = await fillOwnFamily(page, ' A');
  await eligibility.selectOption('yes');
  await page.getByRole('button', { name: 'Work out shares' }).click();
  await expect(page.getByText('Home tract A', { exact: true })).toBeVisible();

  // Like Back to court family: the typed family leaves the screen before the next one starts.
  await page.getByRole('button', { name: 'Start another family', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Start your own family', exact: true })).toBeVisible();
  await expect(page.getByText('Home tract A', { exact: true })).toHaveCount(0);
  await expect(page.getByText('Child A', { exact: true })).toHaveCount(0);

  const menu = page.getByRole('banner').getByRole('button', { name: 'Menu', exact: true });
  await expect(menu).toHaveCount(1);
  await expectAccessibleFromTop(page, testInfo);
  await menu.click();
  await expect(page.getByRole('dialog', { name: 'Menu' })).toBeVisible();
  await expect(page.locator('#command-search')).toHaveCount(1);
});

test('family A stays cleared when overflowing family B is refused', async ({ page }) => {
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
  await expect(tract).toHaveCount(0);
  // Back to court family shows the court record, and its worksheet holds nothing from family A.
  await page.getByRole('button', { name: 'Back to court family' }).click();
  await expect(page.getByRole('heading', { level: 1 })).toContainText('owners');
  await page.evaluate(() => { location.hash = '#/worksheet?date=today'; });
  const worksheet = page.locator('[data-worksheet]');
  await expect(worksheet.getByRole('row', { name: /J\. C\. Reed/ })).toBeVisible();
  await expect(worksheet.getByText('Home tract A', { exact: true })).toHaveCount(0);
  await expect(worksheet.getByText('Child A', { exact: true })).toHaveCount(0);
});

test('a start link clears the family on screen too', async ({ page }) => {
  await page.goto('./');
  await expectReady(page);
  const { eligibility } = await fillOwnFamily(page, ' A');
  await eligibility.selectOption('yes');
  await page.getByRole('button', { name: 'Work out shares' }).click();
  await expect(page.getByText('Home tract A', { exact: true })).toBeVisible();
  await page.evaluate(() => { location.hash = '#/?start=own'; });
  await expect(page.getByRole('heading', { name: 'Start your own family', exact: true })).toBeVisible();
  await expect(page.getByText('Home tract A', { exact: true })).toHaveCount(0);
});

import { expect, test } from '@playwright/test';
import { addChild, landRows } from './edit-fixture';
import { expectAccessible, expectReady } from './privacy';

test.beforeEach(async ({ page }) => {
  await page.goto('./');
  await expectReady(page);
});

test('add_child_shrinks_later_shares', async ({ page }, testInfo) => {
  await expect(landRows(page).locator('[data-owner="jc-reed"]')).toHaveAttribute('data-num', '5');
  await page.getByRole('button', { name: 'Add a late heir' }).click();
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('9 owners. Smallest share 1/50.');
  const change = page.getByRole('region', { name: 'Shares after replay' });
  await expect(change.getByText('8 owners got smaller')).toBeVisible();
  await expect(change.locator('.replay-outline').getByText('Before', { exact: true })).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath('before-after.png'), animations: 'disabled' });
  await change.getByText('Share changes', { exact: true }).click();
  await expect(change.getByRole('row', { name: /J. C. Reed.*5\/8.*3\/5/ })).toBeVisible();
  await expect(change.getByRole('row', { name: /Late heir.*1\/10/ })).toBeVisible();
  await expect(page.getByRole('region', { name: 'Family' }).getByRole('button', { name: /Late heir/ })).toBeVisible();
  await expectAccessible(page, testInfo);
});

test('undo_restores', async ({ page }) => {
  const before = await landRows(page).innerText();
  await page.getByRole('button', { name: 'Add a late heir' }).click();
  await expect(page.getByRole('heading', { level: 1 })).toContainText('9 owners');
  await page.getByRole('button', { name: 'Undo edit' }).click();
  await expect.poll(() => landRows(page).innerText()).toBe(before);
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('8 owners. Smallest share 1/40.');
  await expect(page.getByRole('region', { name: 'Shares after replay' })).toHaveCount(0);
});

test('same_name_people_stay_separate', async ({ page }) => {
  await addChild(page, 'Same name');
  await expect(page.getByRole('heading', { level: 1 })).toContainText('9 owners');
  await addChild(page, 'Same name');
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('10 owners. Smallest share 1/60.');
  const owners = landRows(page).getByRole('listitem').filter({ hasText: 'Same name' });
  await expect(owners).toHaveCount(2);
  const ids = await owners.evaluateAll((nodes) => nodes.map((node) => node.getAttribute('data-owner')));
  expect(new Set(ids).size).toBe(2);
});

test('changing_a_death_date_rebuilds_the_timeline', async ({ page }) => {
  await page.getByRole('button', { name: 'Edit family' }).click();
  const sheet = page.getByRole('dialog', { name: 'Edit family' });
  await sheet.getByRole('tab', { name: 'Change a date' }).click();
  await sheet.getByLabel('Person', { exact: true }).selectOption('rachel-norman-reed');
  await sheet.getByLabel('Date', { exact: true }).fill('1919-06-01');
  await sheet.getByRole('button', { name: 'Save and replay' }).click();
  await expect(landRows(page)).toHaveAttribute('data-holdings-asof', '1919-06-01');
  await expect(page.getByRole('slider', { name: 'Year' })).toHaveValue('1919');
});

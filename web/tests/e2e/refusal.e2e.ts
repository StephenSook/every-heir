import { expect, test } from '@playwright/test';
import copy from '../../../docs/refusals.json' with { type: 'json' };
import { landRows } from './edit-fixture';
import { expectAccessible, expectReady } from './privacy';

test.beforeEach(async ({ page }) => {
  await page.goto('./');
  await expectReady(page);
});

test('each_preset_refuses_with_the_catalog_wording', async ({ page }, testInfo) => {
  await page.getByRole('button', { name: 'Edit family' }).click();
  const sheet = page.getByRole('dialog', { name: 'Edit family' });
  await sheet.getByRole('tab', { name: 'Try to break it' }).click();
  for (const [label, code] of [
    ['Own grandfather', 'cycle'],
    ['Child born before parent', 'child_born_before_parent'],
    ['Same person twice', 'duplicate_person'],
    ["Remove widow's election", 'election_unknown'],
    ['Marry a parent', 'married_in_line'],
  ]) {
    await sheet.getByRole('button', { name: label, exact: true }).click();
    const toast = sheet.getByRole('alert').first();
    const { reason, fix } = copy.refusals.find((entry) => entry.code === code)!;
    await expect(toast.getByText(code, { exact: true })).toBeVisible();
    await expect(toast.getByText(reason, { exact: true })).toBeVisible();
    await expect(toast.getByText(fix, { exact: true })).toBeVisible();
    await expect(sheet.getByRole('button', { name: label, exact: true })).toBeFocused();
  }
  await expect(sheet.getByRole('alert')).toHaveCount(3);
  await expectAccessible(page, testInfo);
});

test('last_good_result_stays', async ({ page }) => {
  const before = await landRows(page).innerText();
  await page.getByRole('button', { name: 'Edit family' }).click();
  const sheet = page.getByRole('dialog', { name: 'Edit family' });
  await sheet.getByRole('tab', { name: 'Change a date' }).click();
  await sheet.getByLabel('Person', { exact: true }).selectOption('rachel-norman-reed');
  await sheet.getByLabel('Date', { exact: true }).fill('1968-09-01');
  await sheet.getByRole('button', { name: 'Save and replay' }).click();
  const refusal = sheet.getByRole('alert');
  await expect(refusal).toContainText('rule_date_disputed');
  await expect(refusal).toContainText('Rachel Norman Reed');
  await sheet.getByRole('button', { name: 'Close edit' }).click();
  await expect.poll(() => landRows(page).innerText()).toBe(before);
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('8 owners. Smallest share 1/40.');
  await expect(landRows(page)).toHaveAttribute('data-holdings-asof', '1920-12-31');
});

test('focus_trap_and_return', async ({ page }) => {
  const opener = page.getByRole('button', { name: 'Edit family' });
  await opener.focus();
  await opener.press('Enter');
  const sheet = page.getByRole('dialog', { name: 'Edit family' });
  const close = sheet.getByRole('button', { name: 'Close edit' });
  const submit = sheet.getByRole('button', { name: 'Save and replay' });
  await expect(close).toBeFocused();
  await page.keyboard.press('Shift+Tab');
  await expect(submit).toBeFocused();
  await page.keyboard.press('Tab');
  await expect(close).toBeFocused();
  await page.keyboard.press('Escape');
  await expect(sheet).toHaveCount(0);
  await expect(opener).toBeFocused();
});

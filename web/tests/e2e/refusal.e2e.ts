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

test('stopped_band_shows_after_a_refused_edit', async ({ page }) => {
  const headline = page.getByRole('heading', { level: 1 });
  const before = (await headline.textContent())!;
  const band = page.getByText('Not updated. Shares unchanged.', { exact: true });
  await expect(band).toHaveCount(0);

  await page.getByRole('button', { name: 'Edit family' }).click();
  const sheet = page.getByRole('dialog', { name: 'Edit family' });
  await sheet.getByRole('tab', { name: 'Change a date' }).click();
  await sheet.getByLabel('Person', { exact: true }).selectOption('rachel-norman-reed');
  await sheet.getByLabel('Date', { exact: true }).fill('1968-09-01');
  await sheet.getByRole('button', { name: 'Save and replay' }).click();
  await expect(sheet.getByRole('alert')).toContainText('rule_date_disputed');
  await sheet.getByRole('button', { name: 'Close edit' }).click();

  await expect(band).toBeVisible();
  await expect(headline).toHaveText(before);
  await expect(page.locator('h1 + p').and(band)).toBeVisible();
  await page.evaluate(() => window.scrollTo(0, 0));
  const headlineBox = (await headline.boundingBox())!;
  const bandBox = (await band.boundingBox())!;
  const landBarBox = (await page.locator('.land-stage > .land-strip').boundingBox())!;
  expect(bandBox.y).toBeGreaterThanOrEqual(headlineBox.y + headlineBox.height);
  expect(bandBox.y).toBeLessThan(landBarBox.y);

  await page.getByRole('alert').getByRole('button', { name: 'Dismiss' }).click();
  await expect(band).toHaveCount(0);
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

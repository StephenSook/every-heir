import { readFile } from 'node:fs/promises';
import { expect, test } from '@playwright/test';
import { expectAccessibleFromTop, expectReady } from './privacy';
import { expectPhoneWidth, fillStateForm } from './state-form-fixture';

test('each tract starts in Georgia and shows the facts its state needs', async ({ page }, testInfo) => {
  await page.goto('./#/?start=own');
  await expectReady(page);
  const form = page.locator('.own-family form');
  const state = form.getByRole('combobox', { name: 'State', exact: true });
  await expect(state).toHaveValue('GA');
  await expect(state.locator('option')).toHaveText(['Georgia', 'Florida', 'New York']);
  await expect(form.getByLabel(/homestead at death|later generations listed/)).toHaveCount(0);

  await state.focus();
  await expect(state).toBeFocused();
  await state.press('ArrowDown');
  await expect(state).toHaveValue('FL');
  const homestead = form.getByLabel(/homestead at death/);
  await expect(homestead.locator('option')).toHaveText(['Not sure', 'Yes', 'No']);
  await expect(homestead).toHaveValue('');
  await expect(form.getByLabel(/later generations listed/)).toHaveValue('');
  await expectPhoneWidth(page);
  await expectAccessibleFromTop(page, testInfo);

  await state.selectOption('NY');
  await expect(homestead).toHaveCount(0);
  await expect(form.getByLabel(/later generations listed/)).toBeVisible();
});

test('a family file keeps each tract and its answers when reopened', async ({ page }) => {
  const { first, second, form } = await fillStateForm(page, 'FL');
  await second.getByLabel(/homestead at death/).selectOption('no');
  const [download] = await Promise.all([
    page.waitForEvent('download'),
    form.getByRole('button', { name: 'Save family file' }).click(),
  ]);
  const contents = await readFile(await download.path());
  await form.getByRole('button', { name: 'Remove tract' }).click();
  await expect(second).toHaveCount(0);
  await form.getByLabel('Open family file').setInputFiles({ name: 'family.json', mimeType: 'application/json', buffer: contents });
  await expect(second.getByRole('combobox', { name: 'State', exact: true })).toHaveValue('FL');
  await expect(second.getByLabel(/homestead at death/)).toHaveValue('no');
  await expect(first.getByLabel(/later generations listed/)).toHaveValue('yes');
  await expect(form.getByLabel('Birth year or date').last()).toHaveValue('1980');
  await form.getByRole('button', { name: 'Work out shares' }).click();
  await expect(page.getByRole('region', { name: 'FL parcel' }).getByRole('heading', { name: 'Spouse 1/1' })).toBeVisible();
});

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
  await expect(state.locator('option')).toHaveText([
    'Georgia', 'Florida', 'New York', 'North Carolina', 'South Carolina', 'Texas', 'Virginia', 'Alabama',
  ]);
  const estateQuestions = form.getByLabel(/usual land shares|parents who could inherit entered, each with a child link|at least five days/);
  await expect(form.getByLabel(/homestead at death|later generations listed|Birth year or date/)).toHaveCount(0);
  await expect(estateQuestions).toHaveCount(0);

  // The state comes next in the tab order after the death date, with a visible focus ring. A letter
  // picks the matching state on every platform. ArrowDown would not: on macOS it opens the menu.
  await form.getByLabel('Date of death or range').focus();
  await page.keyboard.press('Tab');
  await expect(state).toBeFocused();
  expect(await state.evaluate((element) => getComputedStyle(element).outlineStyle)).not.toBe('none');
  await page.keyboard.press('f');
  await expect(state).toHaveValue('FL');
  const homestead = form.getByLabel(/homestead at death/);
  await expect(homestead.locator('option')).toHaveText(['Not sure', 'Yes', 'No']);
  await expect(homestead).toHaveValue('');
  await expect(form.getByLabel('Birth year or date')).toBeVisible();
  await expect(form.getByLabel(/later generations listed/)).toHaveValue('');
  await expect(estateQuestions).toHaveCount(0);
  await expectPhoneWidth(page);
  await expectAccessibleFromTop(page, testInfo);

  await state.selectOption('NY');
  await expect(homestead).toHaveCount(0);
  await expect(form.getByLabel(/later generations listed/)).toBeVisible();
  await expect(estateQuestions).toHaveCount(0);
  for (const code of ['NC', 'SC', 'TX', 'VA']) {
    await state.selectOption(code);
    await expect(estateQuestions).toHaveCount(1);
    await expect(form.getByLabel(/usual land shares/)).toHaveValue('');
  }
  await state.selectOption('AL');
  await expect(estateQuestions).toHaveCount(3);
});

test('a family file keeps each tract and its answers when reopened', async ({ page }, testInfo) => {
  const { first, second, form } = await fillStateForm(page, 'FL');
  await second.getByLabel(/homestead at death/).selectOption('no');
  await expectPhoneWidth(page);
  await expectAccessibleFromTop(page, testInfo);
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

test('the first holder can inherit from the holder of another tract after reopening', async ({ page, browserName }) => {
  // Use the parent and child dates from the ga-fl-second-death worked example.
  await page.goto('./#/?start=own');
  await expectReady(page);
  const form = page.locator('.own-family form');
  const first = form.getByRole('group', { name: 'Land and first holder' });
  await first.getByLabel('First holder', { exact: true }).fill('Child');
  await first.getByLabel('Tract name').fill('GA parcel');
  await first.getByLabel('Date of death or range').fill('2024-10-01');
  await form.getByRole('button', { name: 'Add an heir' }).click();
  const parent = form.getByRole('group', { name: 'Heir 1', exact: true });
  await parent.getByLabel('Name or role').fill('Owner');
  await parent.getByLabel('Survival evidence').selectOption('died');
  const parentDeath = parent.getByLabel('Evidence date');
  await parentDeath.fill('2024-06-01');
  await form.getByRole('button', { name: 'Add a tract' }).click();
  const second = form.getByRole('group', { name: 'Tract 2' });
  await second.getByLabel('Tract name').fill('FL parcel');
  await second.getByRole('combobox', { name: 'First holder', exact: true }).selectOption({ label: 'Owner' });
  await second.getByRole('combobox', { name: 'State', exact: true }).selectOption('FL');
  const homestead = second.getByLabel("Was this tract Owner's homestead at death?");
  await homestead.selectOption('no');
  const birth = first.getByLabel('Birth year or date');
  await birth.fill('1980');
  await form.getByRole('button', { name: 'Add a child link' }).click();
  const link = form.getByRole('group', { name: 'Child link 1', exact: true });
  const child = link.getByRole('combobox', { name: 'Child', exact: true });
  await child.selectOption({ label: 'Child' });
  await link.getByRole('combobox', { name: 'Parent', exact: true }).selectOption({ label: 'Owner' });
  await link.getByRole('combobox', { name: /^Is / }).selectOption('yes');
  await parent.getByLabel(/later generations listed/).selectOption('yes');
  await expectPhoneWidth(page);

  const [download] = await Promise.all([
    page.waitForEvent('download'),
    form.getByRole('button', { name: 'Save family file' }).click(),
  ]);
  const contents = await readFile(await download.path());
  await form.getByRole('button', { name: 'Remove child link' }).click();
  await birth.fill('');
  await form.getByLabel('Open family file').setInputFiles({ name: 'family.json', mimeType: 'application/json', buffer: contents });
  await expect(birth).toHaveValue('1980');
  await expect(child.locator('option:checked')).toHaveText('Child');
  await expect(link.getByRole('combobox', { name: 'Parent', exact: true }).locator('option:checked')).toHaveText('Owner');
  await expect(homestead).toHaveValue('no');

  await parentDeath.fill('2024-06-02');
  await expect(homestead).toHaveValue('');
  // Playwright's Firefox stalls on a second download from one page, so there the cleared answer is
  // checked in the form only. The other browsers also save the edited family and reopen it.
  if (browserName !== 'firefox') {
    const [editedDownload] = await Promise.all([
      page.waitForEvent('download'),
      form.getByRole('button', { name: 'Save family file' }).click(),
    ]);
    const editedContents = await readFile(await editedDownload.path());
    await homestead.selectOption('yes');
    await form.getByLabel('Open family file').setInputFiles({ name: 'edited-family.json', mimeType: 'application/json', buffer: editedContents });
  }
  await expect(parentDeath).toHaveValue('2024-06-02');
  await expect(homestead).toHaveValue('');
  await expect(parent.getByLabel(/later generations listed/)).toHaveValue('yes');

  await form.getByRole('button', { name: 'Work out shares' }).click();
  const land = page.locator('.state-land');
  const florida = land.getByRole('region', { name: 'FL parcel' });
  await expect(florida.getByText('fl_homestead_unknown', { exact: true })).toBeVisible();
  await land.getByRole('button', { name: 'Change this family' }).click();
  await homestead.selectOption('no');
  await form.getByRole('button', { name: 'Work out shares' }).click();
  await land.getByLabel('Date to check').fill('2024-07-01');
  await land.getByRole('button', { name: 'Check date' }).click();
  await expect(florida.getByRole('heading', { name: 'Child 1/1' })).toBeVisible();
});

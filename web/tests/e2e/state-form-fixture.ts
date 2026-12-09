import { expect, type Page } from '@playwright/test';
import { expectReady } from './privacy';

// The people and dates are from ga-fl-shared-child in vectors/states.json.
export async function fillStateForm(page: Page, state: 'FL' | 'NY') {
  await page.goto('./#/?start=own');
  await expectReady(page);
  const form = page.locator('.own-family form');
  const first = form.getByRole('group', { name: 'Land and first holder' });
  const heirs = form.getByRole('group', { name: 'Heirs' });
  await first.getByLabel('First holder', { exact: true }).fill('Owner');
  await first.getByLabel('Tract name').fill('GA parcel');
  await first.getByLabel('Date of death or range').fill('2024-06-01');
  await form.getByRole('button', { name: 'Add a tract' }).click();
  const second = form.getByRole('group', { name: 'Tract 2' });
  await second.getByLabel('Tract name').fill(`${state} parcel`);
  await second.getByRole('combobox', { name: 'State', exact: true }).selectOption(state);

  for (const [index, name] of ['Spouse', ...(state === 'FL' ? ['Child'] : [])].entries()) {
    await heirs.getByRole('button', { name: 'Add an heir' }).click();
    const row = heirs.getByRole('group', { name: `Heir ${index + 1}` });
    await row.getByLabel('Name or role').fill(name);
    await row.getByLabel('Survival evidence').selectOption('alive');
    await row.getByLabel('Evidence date').fill('2025-01-01');
    await row.getByLabel('Birth year or date').fill(index === 0 ? '1951' : '1980');
  }

  await form.getByRole('button', { name: 'Add a marriage' }).click();
  await form.getByLabel('Surviving spouse').selectOption({ label: 'Spouse' });
  await form.getByLabel("Spouse's sex").selectOption('F');

  if (state === 'FL') {
    for (const [index, parent] of ['Owner', 'Spouse'].entries()) {
      await form.getByRole('button', { name: 'Add a child link' }).click();
      const link = form.getByRole('group', { name: `Child link ${index + 1}` });
      await link.getByRole('combobox', { name: 'Child', exact: true }).selectOption({ label: 'Child' });
      await link.getByRole('combobox', { name: 'Parent', exact: true }).selectOption({ label: parent });
      await link.getByRole('combobox', { name: /^Is / }).selectOption('yes');
    }
    await heirs.getByRole('group', { name: 'Heir 1' }).getByLabel(/later generations listed/).selectOption('yes');
  }

  await first.getByLabel(/later generations listed/).selectOption('yes');
  return { first, second, form };
}

// No sideways scroll at the project's own width, or on a 320 or 390 px phone.
export async function expectPhoneWidth(page: Page) {
  const viewport = page.viewportSize()!;
  for (const width of [viewport.width, 320, 390]) {
    await page.setViewportSize({ width, height: viewport.height });
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth), `${width} px`).toBe(true);
  }
  await page.setViewportSize(viewport);
}

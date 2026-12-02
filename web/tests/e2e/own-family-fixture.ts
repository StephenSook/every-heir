import type { Page } from '@playwright/test';

// Test fixture: private values for the new-family form, never shipped as a family.
export async function fillOwnFamily(page: Page, suffix = '') {
  const name = (role: string) => `${role}${suffix}`;
  await page.getByRole('button', { name: 'Start your own family' }).click();
  await page.getByLabel('First holder', { exact: true }).fill(name('Parent'));
  await page.getByLabel('Tract name').fill(name('Home tract'));
  await page.getByLabel('First holder share').fill('1/1');
  await page.getByLabel('Date of death or range').fill('2010-05-01');
  const heirs = page.getByRole('group', { name: 'Heirs', exact: true });
  for (const role of ['Child', 'Spouse']) {
    await heirs.getByRole('button', { name: 'Add an heir' }).click();
    const row = heirs.getByRole('group', { name: `Heir ${role === 'Child' ? 1 : 2}` });
    await row.getByLabel('Name or role').fill(name(role));
    await row.getByRole('combobox', { name: 'Survival evidence' }).selectOption('alive');
    await row.getByLabel('Evidence date').fill('2015-01-01');
  }
  await page.getByRole('button', { name: 'Add a marriage' }).click();
  await page.getByRole('combobox', { name: 'Surviving spouse' }).selectOption({ label: name('Spouse') });
  await page.getByRole('combobox', { name: "Spouse's sex" }).selectOption('F');
  await page.getByRole('button', { name: 'Add a child link' }).click();
  await page.getByRole('combobox', { name: 'Child', exact: true }).selectOption({ label: name('Child') });
  await page.getByRole('combobox', { name: 'Parent', exact: true }).selectOption({ label: name('Parent') });
  return { name, eligibility: page.getByRole('combobox', { name: `Is ${name('Child')} a birth child`, exact: false }) };
}

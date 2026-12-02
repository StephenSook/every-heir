import type { Page } from '@playwright/test';

// Test fixture: private values for the new-family form, never shipped as a family.
export async function fillOwnFamily(page: Page, suffix = '', overflow = false) {
  const name = (role: string) => `${role}${suffix}`;
  await page.getByRole('button', { name: /^Start (your own|another) family$/ }).click();
  await page.getByLabel('First holder', { exact: true }).fill(name('Parent'));
  await page.getByLabel('Tract name').fill(name('Home tract'));
  await page.getByLabel('First holder share').fill(overflow ? '1/9223372036854775807' : '1/1');
  await page.getByLabel('Date of death or range').fill('2010-05-01');
  const heirs = page.getByRole('group', { name: 'Heirs', exact: true });
  const roles = ['Child', overflow ? 'Second child' : 'Spouse'];
  for (const [index, role] of roles.entries()) {
    await heirs.getByRole('button', { name: 'Add an heir' }).click();
    const row = heirs.getByRole('group', { name: `Heir ${index + 1}` });
    await row.getByLabel('Name or role').fill(name(role));
    await row.getByRole('combobox', { name: 'Survival evidence' }).selectOption('alive');
    await row.getByLabel('Evidence date').fill('2015-01-01');
  }
  if (!overflow) {
    await page.getByRole('button', { name: 'Add a marriage' }).click();
    await page.getByRole('combobox', { name: 'Surviving spouse' }).selectOption({ label: name('Spouse') });
    await page.getByRole('combobox', { name: "Spouse's sex" }).selectOption('F');
  }
  for (const [index, role] of (overflow ? roles : ['Child']).entries()) {
    await page.getByRole('button', { name: 'Add a child link' }).click();
    const link = page.getByRole('group', { name: `Child link ${index + 1}`, exact: true });
    await link.getByRole('combobox', { name: 'Child', exact: true }).selectOption({ label: name(role) });
    await link.getByRole('combobox', { name: 'Parent', exact: true }).selectOption({ label: name('Parent') });
    if (overflow) await link.getByRole('combobox', { name: /^Is / }).selectOption('yes');
  }
  return { name, eligibility: page.getByRole('combobox', { name: `Is ${name('Child')} a birth child`, exact: false }) };
}

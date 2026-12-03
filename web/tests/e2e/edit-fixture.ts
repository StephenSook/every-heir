import type { Page } from '@playwright/test';

export function landRows(page: Page) {
  return page.getByRole('list', { name: /^Owners of the tract on/ });
}

export async function addChild(page: Page, name: string) {
  await page.getByRole('button', { name: 'Edit family' }).click();
  const sheet = page.getByRole('dialog', { name: 'Edit family' });
  await sheet.getByLabel('Name or role').fill(name);
  await sheet.getByLabel('Parent', { exact: true }).selectOption('rachel-norman-reed');
  await sheet.getByLabel('Birth date').fill('1890-01-01');
  await sheet.getByLabel('Last known alive').fill('1923-01-27');
  await sheet.getByRole('combobox', { name: new RegExp(`^Is ${name} a birth child able to inherit`) }).selectOption('yes');
  await sheet.getByRole('button', { name: 'Save and replay' }).click();
}

import { expect, test } from '@playwright/test';
import { expectAccessibleFromTop, expectReady } from './privacy';

// Test fixture, not evidence: a typed-in family. The first holder dies in 2010 leaving two children.
// One of them dies in 2020 with no spouse and no child, so that child's half goes by nearest degree
// to the surviving brother or sister (O.C.G.A. 53-2-1(c)(5)), as the engine settles it.
test('a typed-in child who dies with no spouse or child leaves the half to the surviving sibling', async ({ page }, testInfo) => {
  await page.goto('./');
  await expectReady(page);
  await page.getByRole('button', { name: 'Start your own family', exact: true }).click();
  await page.getByLabel('First holder', { exact: true }).fill('Parent');
  await page.getByLabel('Tract name').fill('Home tract');
  await page.getByLabel('First holder share').fill('1/1');
  await page.getByLabel('Date of death or range').fill('2010-05-01');
  const heirs = page.getByRole('group', { name: 'Heirs', exact: true });
  const entered = [['Child who died', 'died', '2020-03-01'], ['Child who lived', 'alive', '2025-01-01']] as const;
  for (const [index, [name, evidence, day]] of entered.entries()) {
    await heirs.getByRole('button', { name: 'Add an heir' }).click();
    const row = heirs.getByRole('group', { name: `Heir ${index + 1}` });
    await row.getByLabel('Name or role').fill(name);
    await row.getByRole('combobox', { name: 'Survival evidence' }).selectOption(evidence);
    await row.getByLabel('Evidence date').fill(day);
  }
  for (const [index, [name]] of entered.entries()) {
    await page.getByRole('button', { name: 'Add a child link' }).click();
    const link = page.getByRole('group', { name: `Child link ${index + 1}`, exact: true });
    await link.getByRole('combobox', { name: 'Child', exact: true }).selectOption({ label: name });
    await link.getByRole('combobox', { name: 'Parent', exact: true }).selectOption({ label: 'Parent' });
    await link.getByRole('combobox', { name: /^Is / }).selectOption('yes');
  }
  await page.getByRole('button', { name: 'Work out shares', exact: true }).click();
  await expect(page.locator('.land-case')).toContainText('Your family');
  await expect(page.getByRole('main').getByRole('alert')).toHaveCount(0);

  const owners = page.locator('.land-owners [data-owner]');
  await expect(owners).toHaveCount(1);
  await expect(owners.filter({ hasText: 'Child who lived' })).toContainText('1/1');
  await owners.getByRole('button').click();
  const panel = page.locator('[data-share-path]');
  await expect(panel).toContainText('O.C.G.A. 53-2-1(c)(5)');
  await expectAccessibleFromTop(page, testInfo);
});

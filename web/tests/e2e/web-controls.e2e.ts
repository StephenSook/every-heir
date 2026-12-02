import { expect, test } from '@playwright/test';
import { fillOwnFamily } from './own-family-fixture';
import { expectAccessible, expectReady } from './privacy';

test('keyboard opens and closes the menu and its state is announced', async ({ page }, testInfo) => {
  await page.goto('./');
  await expectReady(page);
  const menu = page.getByRole('button', { name: 'Menu', exact: true, includeHidden: true });
  await expect(menu).toHaveAttribute('aria-expanded', 'false');
  await menu.focus();
  await page.keyboard.press('/');
  const dialog = page.getByRole('dialog', { name: 'Menu' });
  await expect(dialog.getByRole('searchbox')).toBeFocused();
  await expect(menu).toHaveAttribute('aria-expanded', 'true');
  await expectAccessible(page, testInfo);
  await page.keyboard.press('Escape');
  await expect(menu).toBeFocused();
  await expect(menu).toHaveAttribute('aria-expanded', 'false');

  await menu.press('Space');
  await dialog.getByRole('button', { name: 'Judge path' }).click();
  const install = page.getByText('Install for offline use', { exact: true });
  await install.click();
  await expect(page.getByText(/iPhone.*Share.*Add to Home Screen/)).toBeVisible();
  await expect(page.getByText(/Android.*Chrome.*Install/)).toBeVisible();

  await page.locator('#engine-status').getByRole('button', { name: 'Under the hood' }).click();
  await expect(page.getByRole('region', { name: 'Under the hood' }).locator('details').first()).toHaveAttribute('open', '');
});

test('signature status names the facts a family still needs', async ({ page }) => {
  await page.goto('./');
  await expectReady(page);
  const { eligibility } = await fillOwnFamily(page);
  for (const date of await page.getByLabel('Evidence date').all()) await date.fill('2010-05-02');
  await eligibility.selectOption('yes');
  await page.getByRole('button', { name: 'Work out shares' }).click();
  await expect(page.getByRole('heading', { level: 1 })).toContainText('2 owners');
  const slider = page.getByRole('slider', { name: 'Year' });
  await slider.press('End');
  await expect(slider).toHaveValue('2011');
  await page.getByText('Whose signature', { exact: true }).click();
  const signatures = page.getByRole('table', { name: /Owners on.*2011/ });
  await expect(signatures.getByRole('row', { name: /Child/ })).toContainText('Confirm whether the owner is living.');
});

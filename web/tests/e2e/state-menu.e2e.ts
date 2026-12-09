import { expect, test } from '@playwright/test';
import { expectAccessible, expectReady } from './privacy';

// The state land (the Georgia and Florida worked example, or a typed family with land outside
// Georgia) hides the header links on a phone like every other view, so it must offer the Menu too.
test.skip(({ viewport }) => (viewport?.width ?? 0) > 899, 'The phone projects cover all three browsers.');

test('state_land_offers_the_menu_on_a_phone', async ({ page }, testInfo) => {
  await page.goto('./#/?example=ga-fl-shared-child');
  await expect(page.locator('.state-land .state-tract')).toHaveCount(2);
  const trigger = page.getByRole('button', { name: 'Menu', exact: true });
  await expect(trigger).toBeVisible();
  await expect(trigger).toHaveCount(1);
  await trigger.click();
  const menu = page.getByRole('dialog', { name: 'Menu' });
  await expect(menu.getByRole('button', { name: 'For judges' })).toBeVisible();
  await expect(menu.getByRole('button', { name: 'Court check' })).toBeVisible();
  await expectAccessible(page, testInfo);
  await menu.getByRole('button', { name: 'Back to court family' }).click();
  await expect(menu).toBeHidden();
  await expectReady(page);
  await expect(page.locator('.state-land')).toHaveCount(0);
  await expect(page.getByRole('button', { name: 'Menu', exact: true })).toHaveCount(1);
  await expect(page.locator('#land h1')).toBeFocused();
});

for (const [label, heading] of [['Reed v. Norman', 'Reed v. Norman'], ['Bell v. Carter', 'Bell v. Carter']] as const) {
  test(`menu_from_the_worked_example_focuses_the_land_heading_${label.split(' ')[0]}`, async ({ page }) => {
    await page.goto('./#/?example=ga-fl-shared-child');
    await expect(page.locator('.state-land .state-tract')).toHaveCount(2);
    await page.getByRole('button', { name: 'Menu', exact: true }).click();
    await page.getByRole('dialog', { name: 'Menu' }).getByRole('button', { name: new RegExp(`^${label}`) }).click();
    await expectReady(page);
    await expect(page.locator('.state-land')).toHaveCount(0);
    await expect(page).toHaveTitle(new RegExp(heading));
    await expect(page.locator('#land h1')).toBeFocused();
  });
}

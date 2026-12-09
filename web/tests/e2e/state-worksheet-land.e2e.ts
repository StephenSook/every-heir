import { expect, test } from '@playwright/test';
import { expectAccessibleFromTop } from './privacy';
import { expectPhoneWidth, fillStateForm } from './state-form-fixture';

test('Florida homestead stops Florida but Georgia still gives shares', async ({ page }, testInfo) => {
  const { second, form } = await fillStateForm(page, 'FL');
  await second.getByLabel(/homestead at death/).selectOption('yes');
  await form.getByRole('button', { name: 'Work out shares' }).click();
  const ga = page.getByRole('region', { name: 'GA parcel' });
  const fl = page.getByRole('region', { name: 'FL parcel' });
  await expect(fl.getByRole('heading', { name: 'Shares stopped' })).toBeVisible();
  await expect(fl.getByText('fl_homestead', { exact: true })).toBeVisible();
  await expect(ga.getByRole('heading', { name: 'Spouse 1/2' })).toBeVisible();
  await expectAccessibleFromTop(page, testInfo);
  await expectPhoneWidth(page);

  await page.getByRole('button', { name: 'Change this family' }).click();
  await second.getByLabel(/homestead at death/).selectOption('');
  await form.getByRole('button', { name: 'Work out shares' }).click();
  await expect(fl.getByText('fl_homestead_unknown', { exact: true })).toBeVisible();
  await expect(ga.getByRole('heading', { name: 'Child 1/2' })).toBeVisible();
});

test('New York shows its law and stops when the child list is unconfirmed', async ({ page }) => {
  const { first, form } = await fillStateForm(page, 'NY');
  await form.getByRole('button', { name: 'Work out shares' }).click();
  const ny = page.getByRole('region', { name: 'NY parcel' });
  await expect(ny.getByRole('heading', { name: 'Spouse 1/1' })).toBeVisible();
  await expect(ny.getByRole('link', { name: 'N.Y. EPTL § 4-1.1(a)(2)' }))
    .toHaveAttribute('href', 'https://www.nysenate.gov/legislation/laws/EPT/4-1.1');
  await expect(ny.getByText('Statute-checked. No court cases yet.')).toBeVisible();
  await page.getByRole('button', { name: 'Change this family' }).click();
  await first.getByLabel(/later generations listed/).selectOption('no');
  await form.getByRole('button', { name: 'Work out shares' }).click();
  await expect(ny.getByText('state_descendants_incomplete', { exact: true })).toBeVisible();
  await expect(page.getByRole('region', { name: 'GA parcel' }).getByRole('heading', { name: 'Spouse 1/1' })).toBeVisible();
});

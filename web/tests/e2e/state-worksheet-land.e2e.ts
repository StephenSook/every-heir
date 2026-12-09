import { expect, test } from '@playwright/test';
import { expectAccessibleFromTop, expectReady } from './privacy';
import { expectPhoneWidth, fillStateForm } from './state-form-fixture';

test('the judge opens a worked example and the state rules give different shares', async ({ page }, testInfo) => {
  const failures: string[] = [];
  page.on('pageerror', (error) => failures.push(error.message));
  page.on('console', (message) => { if (message.type() === 'error') failures.push(message.text()); });
  await page.goto('./#/judge');
  await expectReady(page);
  await page.getByRole('link', { name: 'Open the Georgia and Florida worked example' }).click();
  await expect(page.getByRole('heading', { name: 'Georgia and Florida worked example' })).toBeFocused();
  const land = page.locator('.state-land');
  const ga = land.getByRole('region', { name: 'GA parcel' });
  const fl = land.getByRole('region', { name: 'FL parcel' });
  await expect(land.getByText('Land follows the law of its state. Not legal advice.')).toBeVisible();
  // The example's own reason, from vectors/states.json, says why the two states differ.
  await expect(land.getByText(/^O\.C\.G\.A\. § 53-2-1\(c\)\(1\): spouse and child share equally\. .*so the spouse takes the Florida tract\.$/))
    .toBeVisible();
  await expect(ga.getByRole('heading', { name: 'Child 1/2' })).toBeVisible();
  await expect(ga.getByRole('heading', { name: 'Spouse 1/2' })).toBeVisible();
  await expect(ga.getByRole('link', { name: 'Court check' })).toBeVisible();
  await expect(fl.getByRole('heading', { name: 'Spouse 1/1' })).toBeVisible();
  await expect(fl.getByText('Statute-checked. No court cases yet.')).toBeVisible();
  await expect(fl.getByRole('link', { name: 'Fla. Stat. § 732.102(2)' }))
    .toHaveAttribute('href', /^https:\/\/www\.leg\.state\.fl\.us\//);
  await expect(fl.locator('blockquote')).toContainText('the entire intestate estate.');
  await expectPhoneWidth(page);
  // Before the axe run: axe's injected stylesheet is a CSP error in WebKit's console.
  expect(failures).toEqual([]);
  await expectAccessibleFromTop(page, testInfo);

  await land.getByLabel('Date to check').fill('2024-05-31');
  await land.getByRole('button', { name: 'Check date' }).click();
  await expect(fl.getByRole('heading', { name: 'Owner 1/1' })).toBeVisible();
  await expect(fl.getByText('Original holding.')).toBeVisible();
});

test('Florida homestead stops Florida but Georgia still gives shares', async ({ page }, testInfo) => {
  const { second, form } = await fillStateForm(page, 'FL');
  await second.getByLabel(/homestead at death/).selectOption('yes');
  await form.getByRole('button', { name: 'Work out shares' }).click();
  const ga = page.getByRole('region', { name: 'GA parcel' });
  const fl = page.getByRole('region', { name: 'FL parcel' });
  await expect(fl.getByRole('heading', { name: 'Shares stopped' })).toBeVisible();
  await expect(fl.getByText('fl_homestead', { exact: true })).toBeVisible();
  await expect(fl.getByText("At Owner's death.", { exact: true })).toBeVisible();
  await expect(ga.getByRole('heading', { name: 'Spouse 1/2' })).toBeVisible();
  await expectAccessibleFromTop(page, testInfo);
  await expectPhoneWidth(page);

  await page.getByRole('button', { name: 'Change this family' }).click();
  await second.getByLabel(/homestead at death/).selectOption('');
  await form.getByRole('button', { name: 'Work out shares' }).click();
  await expect(fl.getByText('fl_homestead_unknown', { exact: true })).toBeVisible();
  await expect(ga.getByRole('heading', { name: 'Child 1/2' })).toBeVisible();
});

test('New York shows its law and stops when the child list is unconfirmed', async ({ page }, testInfo) => {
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
  await expect(ny.getByText("At Owner's death.", { exact: true })).toBeVisible();
  await expect(page.getByRole('region', { name: 'GA parcel' }).getByRole('heading', { name: 'Spouse 1/1' })).toBeVisible();
  await expectPhoneWidth(page);
  await expectAccessibleFromTop(page, testInfo);
});

test('a family worked out earlier stays hidden while the worked example opens', async ({ page }) => {
  const { form } = await fillStateForm(page, 'NY');
  await form.getByRole('button', { name: 'Work out shares' }).click();
  await expect(page.getByRole('heading', { name: 'Your land shares' })).toBeVisible();
  // The phone header folds its links into the menu, so this goes the way the header link does.
  await page.evaluate(() => { location.hash = '#/judge'; });
  await expect(page.getByRole('heading', { name: 'For judges', level: 1 })).toBeVisible();
  // Records whether the earlier family's land ever shows, even for one frame, once the link is pressed.
  await page.evaluate(() => {
    const seen = document.documentElement.dataset;
    new MutationObserver(() => {
      const shown = [...document.querySelectorAll<HTMLElement>('.state-land')]
        .some((land) => !land.hidden && land.querySelector('h1')?.textContent === 'Your land shares');
      if (shown) seen.staleLand = 'shown';
    }).observe(document.body, { subtree: true, childList: true, attributes: true, attributeFilter: ['hidden'] });
  });
  await page.getByRole('link', { name: 'Open the Georgia and Florida worked example' }).click();
  await expect(page.getByRole('heading', { name: 'Georgia and Florida worked example' })).toBeFocused();
  await expect(page.getByRole('region', { name: 'FL parcel' }).getByRole('heading', { name: 'Spouse 1/1' })).toBeVisible();
  await expect(page.getByRole('region', { name: 'NY parcel' })).toHaveCount(0);
  expect(await page.evaluate(() => document.documentElement.dataset.staleLand)).toBeUndefined();
});

test('a Florida share the engine refuses leaves the Georgia shares', async ({ page }) => {
  const { second, form } = await fillStateForm(page, 'FL');
  await second.getByLabel(/homestead at death/).selectOption('no');
  await second.getByLabel('First holder share').fill('2/1');
  await form.getByRole('button', { name: 'Work out shares' }).click();
  const fl = page.getByRole('region', { name: 'FL parcel' });
  await expect(fl.getByRole('heading', { name: 'Shares stopped' })).toBeVisible();
  await expect(fl.getByText('A fact for this state could not be entered.', { exact: true })).toBeVisible();
  await expect(fl.getByText('bad_value', { exact: true })).toBeVisible();
  await expect(page.getByRole('region', { name: 'GA parcel' }).getByRole('heading', { name: 'Spouse 1/2' })).toBeVisible();
});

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
  const courtChecks = ga.getByRole('link', { name: 'Georgia engine court checks', exact: true });
  await expect(courtChecks).toBeVisible();
  await expect(courtChecks).toHaveAttribute('href', '#/check');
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

test('a long exact share fits in its owner heading at 320 px', async ({ page }) => {
  const { first, form } = await fillStateForm(page, 'NY');
  const fraction = '9223372036854775806/9223372036854775807';
  await first.getByLabel('First holder share').fill(fraction);
  await form.getByRole('button', { name: 'Work out shares' }).click();

  await page.setViewportSize({ width: 320, height: page.viewportSize()!.height });
  const ga = page.getByRole('region', { name: 'GA parcel' });
  const owner = ga.getByRole('heading', { name: `Spouse ${fraction}`, exact: true });
  await expect(owner).toBeVisible();
  expect(await owner.evaluate((heading) => heading.scrollWidth <= heading.clientWidth)).toBe(true);
  await expectPhoneWidth(page);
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

test('New York gives the spouse the tract only after the estate record rules out EPTL 5-1.2', async ({ page }) => {
  const { first, form } = await fillStateForm(page, 'NY');
  const rights = first.getByLabel(/usual land shares/);
  await expect(rights).toHaveValue('');
  await expect(first.getByText(/N\.Y\. EPTL § 5-1\.2, which can bar a spouse/)).toBeVisible();
  await form.getByRole('button', { name: 'Work out shares' }).click();
  const ny = page.getByRole('region', { name: 'NY parcel' });
  await expect(ny.getByText('state_special_rights_unresolved', { exact: true })).toBeVisible();
  await expect(ny.getByRole('heading', { name: 'Spouse 1/1' })).toHaveCount(0);
  // Georgia land in the same family still gets its shares.
  await expect(page.getByRole('region', { name: 'GA parcel' }).getByRole('heading', { name: 'Spouse 1/1' })).toBeVisible();
  await expectPhoneWidth(page);

  await page.getByRole('button', { name: 'Change this family' }).click();
  // No says something changes the usual shares, which doesn't establish a disqualification: it stops too.
  await rights.selectOption('no');
  await form.getByRole('button', { name: 'Work out shares' }).click();
  await expect(ny.getByText('state_special_rights_unresolved', { exact: true })).toBeVisible();
  await expect(ny.getByRole('heading', { name: 'Spouse 1/1' })).toHaveCount(0);
  await page.getByRole('button', { name: 'Change this family' }).click();
  await rights.selectOption('yes');
  await form.getByRole('button', { name: 'Work out shares' }).click();
  await expect(ny.getByRole('heading', { name: 'Spouse 1/1' })).toBeVisible();
});

test('a New York answer given for one spouse is asked again when the marriage names another', async ({ page }) => {
  const { first, form } = await fillStateForm(page, 'NY');
  const heirs = form.getByRole('group', { name: 'Heirs' });
  await heirs.getByRole('button', { name: 'Add an heir' }).click();
  const row = heirs.getByRole('group', { name: 'Heir 2' });
  await row.getByLabel('Name or role').fill('Second spouse');
  await row.getByLabel('Survival evidence').selectOption('alive');
  await row.getByLabel('Evidence date').fill('2025-01-01');
  await row.getByLabel('Birth year or date').fill('1952');
  const rights = first.getByLabel(/usual land shares/);
  await rights.selectOption('yes');
  await form.getByLabel('Surviving spouse').selectOption({ label: 'Second spouse' });
  await expect(rights).toHaveValue('');
  await form.getByLabel("Spouse's sex").selectOption('M');
  await form.getByRole('button', { name: 'Work out shares' }).click();
  const ny = page.getByRole('region', { name: 'NY parcel' });
  await expect(ny.getByText('state_special_rights_unresolved', { exact: true })).toBeVisible();
  await expect(ny.getByRole('heading', { name: 'Second spouse 1/1' })).toHaveCount(0);
});

test('New York shows its law and stops when the child list is unconfirmed', async ({ page }, testInfo) => {
  const { first, form } = await fillStateForm(page, 'NY');
  await first.getByLabel(/usual land shares/).selectOption('yes');
  await form.getByRole('button', { name: 'Work out shares' }).click();
  const ny = page.getByRole('region', { name: 'NY parcel' });
  await expect(ny.getByRole('heading', { name: 'Spouse 1/1' })).toBeVisible();
  await expect(ny.getByRole('link', { name: 'N.Y. EPTL § 4-1.1(a)(2)' }))
    .toHaveAttribute('href', 'https://www.nysenate.gov/legislation/laws/EPT/4-1.1');
  await expect(ny.getByText('Statute-checked. A smaller court check of four New York opinions is in the repo.'))
    .toBeVisible();
  await expect(ny.getByText('Statute-checked. No court cases yet.')).toHaveCount(0);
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

test('two Georgia tracts open on the last settled death, as one does', async ({ page }) => {
  // Owner died in 2024 and the child who took the land died in 2025 with no heir entered, so the
  // 2025 death is not worked out. One Georgia tract opens on June 1, 2024 and names that death.
  await page.goto('./#/?start=own');
  await expectReady(page);
  const form = page.locator('.own-family form');
  const first = form.getByRole('group', { name: 'Land and first holder' });
  await first.getByLabel('First holder', { exact: true }).fill('Owner');
  await first.getByLabel('Tract name').fill('First parcel');
  await first.getByLabel('Date of death or range').fill('2024-06-01');
  await form.getByRole('button', { name: 'Add a tract' }).click();
  await form.getByRole('group', { name: 'Tract 2' }).getByLabel('Tract name').fill('Second parcel');
  const heirs = form.getByRole('group', { name: 'Heirs' });
  await heirs.getByRole('button', { name: 'Add an heir' }).click();
  const row = heirs.getByRole('group', { name: 'Heir 1' });
  await row.getByLabel('Name or role').fill('Child');
  await row.getByLabel('Survival evidence').selectOption('died');
  await row.getByLabel('Evidence date').fill('2025-03-01');
  await form.getByRole('button', { name: 'Add a child link' }).click();
  const link = form.getByRole('group', { name: 'Child link 1' });
  await link.getByRole('combobox', { name: 'Child', exact: true }).selectOption({ label: 'Child' });
  await link.getByRole('combobox', { name: 'Parent', exact: true }).selectOption({ label: 'Owner' });
  await link.getByRole('combobox', { name: /^Is / }).selectOption('yes');
  await form.getByRole('button', { name: 'Work out shares' }).click();

  await expect(page.getByText('Shares on June 1, 2024', { exact: true })).toBeVisible();
  for (const name of ['First parcel', 'Second parcel']) {
    const tract = page.getByRole('region', { name });
    await expect(tract.getByRole('heading', { name: 'Child 1/1' })).toBeVisible();
    await expect(tract.getByRole('heading', { name: 'A later death is not worked out' })).toBeVisible();
    await expect(tract.getByText("At Child's death.", { exact: true })).toBeVisible();
    await expect(tract.getByText('no_heirs_in_scope', { exact: true })).toBeVisible();
  }
});

test('a typed draft stays hidden while the worked example opens', async ({ page }) => {
  await page.goto('./#/?start=own');
  await expectReady(page);
  await page.locator('.own-family form').getByLabel('First holder', { exact: true }).fill('Draft holder');
  await page.evaluate(() => { location.hash = '#/judge'; });
  await expect(page.getByRole('heading', { name: 'For judges', level: 1 })).toBeVisible();
  // Records whether the draft form ever shows, even for one frame, once the link is pressed.
  await page.evaluate(() => {
    const seen = document.documentElement.dataset;
    new MutationObserver(() => {
      const shown = [...document.querySelectorAll<HTMLElement>('article.own-family:not(.state-land)')]
        .some((form) => !form.closest('[hidden]'));
      if (shown) seen.draftForm = 'shown';
    }).observe(document.body, { subtree: true, childList: true, attributes: true, attributeFilter: ['hidden'] });
  });
  await page.getByRole('link', { name: 'Open the Georgia and Florida worked example' }).click();
  await expect(page.getByRole('heading', { name: 'Georgia and Florida worked example' })).toBeFocused();
  await expect(page.getByRole('heading', { name: 'Start your own family' })).toHaveCount(0);
  expect(await page.evaluate(() => document.documentElement.dataset.draftForm)).toBeUndefined();
});

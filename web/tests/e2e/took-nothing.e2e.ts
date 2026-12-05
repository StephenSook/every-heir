import { readFileSync } from 'node:fs';
import { expect, test, type Page } from '@playwright/test';
import { fillOwnFamily } from './own-family-fixture';
import { expectAccessible, expectReady } from './privacy';

// The CLI's own "took nothing" lines (web/scripts/left-out-lines.py); the page starts each with a capital.
const cli = JSON.parse(readFileSync(new URL('../fixtures/left-out.json', import.meta.url), 'utf8')) as Record<string, Record<string, string[]>>;
const shown = (line: string) => line.charAt(0).toUpperCase() + line.slice(1);
const family = (page: Page) => page.getByRole('region', { name: 'Family', exact: true });

test("the family chart marks who took nothing at the step's death, in the CLI's words", async ({ page }, testInfo) => {
  await page.goto('./');
  await expectReady(page);
  // Reed opens on 1920, Rachel Norman Reed's death.
  const at = family(page).locator('[data-took-nothing-at="rachel-norman-reed"]');
  await expect(at.locator('p')).toHaveText("At Rachel Norman Reed's death");
  await expect(at.locator('li')).toHaveText(cli['reed-v-norman']['rachel-norman-reed'].map(shown));
  for (const person of ['elizabeth-norman-reed', 'jj-reed']) {
    await expect(family(page).locator(`[data-person="${person}"] [data-took-nothing-mark]`)).toHaveText('Took nothing');
  }
  await expect(family(page).locator('[data-took-nothing-mark]')).toHaveCount(2);
  await expectAccessible(page, testInfo);

  // A step back, at J. J. Reed's death, everyone in the record took a share or was not yet a relative.
  await page.getByRole('button', { name: 'Previous death', exact: true }).click();
  await expect(page.getByRole('slider', { name: 'Year' })).toHaveValue('1899');
  expect(cli['reed-v-norman']['jj-reed']).toEqual([]);
  await expect(family(page).locator('[data-took-nothing-at]')).toHaveCount(0);
  await expect(family(page).locator('[data-took-nothing-mark]')).toHaveCount(0);
});

test("Jones's 1924 step names the four whose line Mollie Nunnally's daughter took", async ({ page }) => {
  await page.goto('./#/?family=jones-v-alexander');
  await expectReady(page);
  const at = family(page).locator('[data-took-nothing-at="mollie-nunnally"]');
  await expect(at.locator('li')).toHaveText(cli['jones-v-alexander']['mollie-nunnally'].map(shown));
  await expect(family(page).locator('[data-took-nothing-mark]')).toHaveCount(4);
});

test('a heir added by an edit, born after the death, is not listed as taking nothing at it', async ({ page }) => {
  await page.goto('./');
  await expectReady(page);
  await page.getByRole('button', { name: 'Edit family' }).click();
  const sheet = page.getByRole('dialog', { name: 'Edit family' });
  await sheet.getByLabel('Name or role').fill('Born 1922');
  await sheet.getByLabel('Parent', { exact: true }).selectOption('jc-reed');
  await sheet.getByLabel('Birth date').fill('1922-01-01');
  await sheet.getByRole('combobox', { name: /^Is Born 1922 a birth child/ }).selectOption('yes');
  await sheet.getByRole('button', { name: 'Save and replay' }).click();
  await expect(family(page).locator('[data-person]', { hasText: 'Born 1922' })).toHaveCount(1);
  // Still on Rachel Norman Reed's 1920 death, the list is the CLI's two lines and no more.
  const at = family(page).locator('[data-took-nothing-at="rachel-norman-reed"]');
  await expect(at.locator('li')).toHaveText(cli['reed-v-norman']['rachel-norman-reed'].map(shown));
});

test('a private family marks who took nothing at its own death', async ({ page }) => {
  await page.goto('./');
  await expectReady(page);
  const { name, eligibility } = await fillOwnFamily(page, ' T');
  // A second child, who died before the parent, took nothing.
  const heirs = page.getByRole('group', { name: 'Heirs', exact: true });
  await heirs.getByRole('button', { name: 'Add an heir' }).click();
  const row = heirs.getByRole('group', { name: 'Heir 3', exact: true });
  await row.getByLabel('Name or role').fill(name('Earlier child'));
  await row.getByRole('combobox', { name: 'Survival evidence' }).selectOption('died');
  await row.getByLabel('Evidence date').fill('2005-01-01');
  await page.getByRole('button', { name: 'Add a child link' }).click();
  const link = page.getByRole('group', { name: 'Child link 2', exact: true });
  await link.getByRole('combobox', { name: 'Child', exact: true }).selectOption({ label: name('Earlier child') });
  await link.getByRole('combobox', { name: 'Parent', exact: true }).selectOption({ label: name('Parent') });
  await link.getByRole('combobox', { name: /^Is / }).selectOption('yes');
  await eligibility.selectOption('yes');
  await page.getByRole('button', { name: 'Work out shares', exact: true }).click();
  await expect(page.getByRole('list', { name: /^Owners of the tract on / })).toBeVisible();
  await expect(family(page).locator('[data-took-nothing-at] li'))
    .toHaveText([`Took nothing: ${name('Earlier child')} (died before this death, 2005-01-01)`]);
  await expect(family(page).locator('[data-took-nothing-mark]')).toHaveCount(1);
});

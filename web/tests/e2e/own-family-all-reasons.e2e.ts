import { readFileSync } from 'node:fs';
import { expect, test } from '@playwright/test';
import { deathDateMessage, shareMessage } from '../../src/ui/family-file';
import { fillOwnFamily } from './own-family-fixture';
import { expectReady } from './privacy';

// Test fixture families, typed into the form, never shipped. The form must show every missing
// fact at once and name the person each refusal is about.
const catalogue = JSON.parse(readFileSync(new URL('../../../docs/refusals.json', import.meta.url), 'utf8')) as {
  refusals: { code: string; reason: string; fix: string }[];
};

test.beforeEach(async ({ page }) => {
  await page.goto('./');
  await expectReady(page);
});

test('the form shows every problem with what was typed at once', async ({ page }) => {
  const { name } = await fillOwnFamily(page, ' A');
  await page.getByLabel('First holder', { exact: true }).fill('');
  await page.getByLabel('First holder share').fill('half');
  await page.getByLabel('Date of death or range').fill('last spring');
  await page.getByRole('button', { name: 'Work out shares' }).click();
  // One submit shows the empty name, the bad date and the bad share, and beside them the child
  // link that hasn't been answered.
  const alert = page.getByRole('alert').filter({ hasText: shareMessage });
  await expect(alert).toContainText('Enter a name or role for each person and a name for the tract.');
  await expect(alert).toContainText(deathDateMessage);
  await expect(alert).toContainText(shareMessage);
  const stop = page.getByRole('alert').filter({ hasText: 'inheritance_unconfirmed' });
  await expect(stop).toContainText(`About ${name('Child')}`);
});

test('every child link not answered yes is listed by name', async ({ page }) => {
  const { name } = await fillOwnFamily(page, ' B');
  const heirs = page.getByRole('group', { name: 'Heirs', exact: true });
  await heirs.getByRole('button', { name: 'Add an heir' }).click();
  const row = heirs.getByRole('group', { name: 'Heir 3' });
  await row.getByLabel('Name or role').fill(name('Second child'));
  await row.getByRole('combobox', { name: 'Survival evidence' }).selectOption('alive');
  await row.getByLabel('Evidence date').fill('2015-01-01');
  await page.getByRole('button', { name: 'Add a child link' }).click();
  const link = page.getByRole('group', { name: 'Child link 2', exact: true });
  await link.getByRole('combobox', { name: 'Child', exact: true }).selectOption({ label: name('Second child') });
  await link.getByRole('combobox', { name: 'Parent', exact: true }).selectOption({ label: name('Parent') });
  await page.getByRole('button', { name: 'Work out shares' }).click();
  const stop = page.getByRole('alert').filter({ hasText: 'inheritance_unconfirmed' });
  await expect(stop).toContainText(`About ${name('Child')}`);
  await expect(stop).toContainText(`About ${name('Second child')}`);
  await expect(stop.getByText('inheritance_unconfirmed', { exact: true })).toHaveCount(2);
});

test('each refusal block names the heir it is about', async ({ page }) => {
  const { name, eligibility } = await fillOwnFamily(page, ' C');
  const heirs = page.getByRole('group', { name: 'Heirs', exact: true });
  // Both heirs were last known alive before the death on 2010-05-01, so neither survival is known.
  for (const index of [1, 2]) {
    await heirs.getByRole('group', { name: `Heir ${index}` }).getByLabel('Evidence date').fill('2009-01-01');
  }
  await eligibility.selectOption('yes');
  await page.getByRole('button', { name: 'Work out shares' }).click();
  const refusal = catalogue.refusals.find((row) => row.code === 'survivorship_unclear')!;
  const stop = page.getByRole('alert').filter({ hasText: 'survivorship_unclear' });
  await expect(stop).toContainText(refusal.reason);
  await expect(stop).toContainText(`About ${name('Spouse')}`);
  await expect(stop).toContainText(`About ${name('Child')}`);
});

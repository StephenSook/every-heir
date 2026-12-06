import { readFileSync } from 'node:fs';
import { expect, test } from '@playwright/test';
import { deathDateMessage, shareMessage } from '../../src/ui/family-file';
import { fillOwnFamily } from './own-family-fixture';
import { expectAccessible, expectReady } from './privacy';

// Test fixture families, typed into the form, never shipped. The form must show every missing
// fact at once and name the person each refusal is about.
const catalogue = JSON.parse(readFileSync(new URL('../../../docs/refusals.json', import.meta.url), 'utf8')) as {
  refusals: { code: string; reason: string; fix: string }[];
};

test.beforeEach(async ({ page }) => {
  await page.goto('./');
  await expectReady(page);
});

test('the form shows every problem with what was typed at once', async ({ page }, testInfo) => {
  const { name } = await fillOwnFamily(page, ' A');
  await page.getByLabel('First holder', { exact: true }).fill('');
  await page.getByLabel('First holder share').fill('half');
  await page.getByLabel('Date of death or range').fill('last spring');
  const heir = page.getByRole('group', { name: 'Heir 2' }).getByLabel('Name or role');
  const heirName = await heir.inputValue();
  await heir.fill('');
  await page.getByRole('button', { name: 'Work out shares' }).click();
  // An empty heir name is named beside the heirs, not with the first holder.
  const heirsGroup = page.getByRole('group', { name: 'Heirs', exact: true });
  const heirAlert = heirsGroup.getByRole('alert').filter({ hasText: 'Enter a name or role for each heir.' });
  await expect(heirAlert).toHaveCount(1);
  await expect(heir).toHaveAttribute('aria-invalid', 'true');
  await expect(heir).toHaveAccessibleDescription('Enter a name or role for each heir.');
  // One submit shows the empty name, the bad date and the bad share, each beside its field, and the
  // child link that hasn't been answered.
  const land = page.getByRole('group', { name: 'Land and first holder' });
  const holder = page.getByLabel('First holder', { exact: true });
  const share = page.getByLabel('First holder share');
  const death = page.getByLabel('Date of death or range');
  const names = land.getByRole('alert').filter({ hasText: 'Enter a name or role for the first holder and a name for the tract.' });
  const dateAlert = land.getByRole('alert').filter({ hasText: deathDateMessage });
  const shareAlert = land.getByRole('alert').filter({ hasText: shareMessage });
  for (const alert of [names, dateAlert, shareAlert]) await expect(alert).toHaveCount(1);
  for (const [field, alert] of [[holder, names], [death, dateAlert], [share, shareAlert]] as const) {
    await expect(field).toHaveAttribute('aria-invalid', 'true');
    await expect(field).toHaveAccessibleDescription((await alert.innerText()).replace(/^! /, ''));
  }
  await expect(page.getByLabel('Tract name')).not.toHaveAttribute('aria-invalid', 'true');
  // Focus goes to the first marked field.
  await expect(holder).toBeFocused();
  const stop = page.getByRole('alert').filter({ hasText: 'inheritance_unconfirmed' });
  await expect(stop).toContainText(`About ${name('Child')}`);
  // Each problem goes as soon as its field is fixed, before another submit.
  await share.fill('1/2');
  await expect(shareAlert).toHaveCount(0);
  await expect(share).not.toHaveAttribute('aria-invalid', 'true');
  await expect(share).not.toHaveAttribute('aria-describedby', /.+/);
  await holder.fill(name('Parent'));
  await expect(names).toHaveCount(0);
  await expect(dateAlert).toHaveCount(1);
  await death.fill('2010-05-01');
  await expect(dateAlert).toHaveCount(0);
  await heir.fill(heirName);
  await expect(heirAlert).toHaveCount(0);
  await expect(page.getByText('Fix the marked fields above.')).toHaveCount(0);
  // Filling the form scrolls a field under the sticky header, which axe reads as a small target. Read
  // the page from the top, once it has stayed there for 200 ms (one full-suite run on firefox-phone
  // found the page off the top when axe ran, after a single scrollTo). page.evaluate awaits the
  // promise; waitForFunction would take the promise itself as a pass and never wait.
  await expect.poll(() => page.evaluate(() => new Promise<number>((resolve) => {
    window.scrollTo({ top: 0, behavior: 'instant' });
    setTimeout(() => resolve(window.scrollY), 200);
  }))).toBe(0);
  await expectAccessible(page, testInfo);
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
  // Both blocks share one code, listed once under Details.
  await expect(stop.locator('[data-refusal-codes] code')).toHaveText(['inheritance_unconfirmed']);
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

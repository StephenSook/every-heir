import { readFileSync } from 'node:fs';
import { expect, test, type Page } from '@playwright/test';
import { landRows } from './edit-fixture';
import { expectAccessible, expectReady } from './privacy';

type Row = { owner: string; num: string; den: string };
// Python's edit_settle.edit_then_settle on the court families (vectors/edit-settle.json): the owners
// each case leaves, which the page must show once its edit settles the stopped death again.
const cases = (JSON.parse(readFileSync(new URL('../../../vectors/edit-settle.json', import.meta.url), 'utf8')) as {
  vectors: { id: string; expect: { holdings: Record<string, Row[]> } }[];
}).vectors;

function owners(id: string) {
  const found = cases.find((vector) => vector.id === id);
  if (!found) throw new Error(`No vector ${id}`);
  return Object.values(found.expect.holdings).flat().map(({ owner, num, den }) => `${owner} ${num}/${den}`).sort();
}

async function landOwners(page: Page) {
  // A tail of small shares folds under one button; open it so every owner is listed.
  const tail = page.locator('button.tail-toggle[aria-expanded="false"]');
  if (await tail.count()) await tail.click();
  return (await landRows(page).locator('[data-owner]').evaluateAll((items) => items.map((item) => {
    const { owner, num, den } = (item as HTMLElement).dataset;
    return `${owner} ${num}/${den}`;
  }))).sort();
}

test("a stop card's election settles the death it asks about", async ({ page }, testInfo) => {
  await page.goto('./#/?family=brittain-bros-v-davis');
  await expectReady(page);
  const card = page.locator('[data-stopped-death="jw-davis"]');
  // The card's fix line, then the control under it.
  await expect(card).toContainText("Add the widow's election if the record states it.");
  const election = card.getByRole('combobox', { name: 'Election' });
  const add = card.getByRole('button', { name: 'Add election' });
  await expect(election).toBeVisible();
  await expect(election.locator('option')).toHaveText(['Choose', "Child's part", 'Dower']);
  // Nothing is chosen for the user: the record decides.
  await expect(election).toHaveValue('');
  for (const control of [election, add]) {
    const box = (await control.boundingBox())!;
    expect(box.height).toBeGreaterThanOrEqual(24);
    expect(box.width).toBeGreaterThanOrEqual(24);
  }
  await expectAccessible(page, testInfo);
  // With nothing chosen, nothing is sent: the card stays and the family isn't edited.
  await add.click();
  await expect(card).toBeVisible();
  await expect(page.getByText(/· Edited family/)).toHaveCount(0);

  await election.selectOption({ label: "Child's part" });
  await add.click();
  await expect(page.getByText(/· Edited family/).first()).toBeVisible();
  await expect(card).toHaveCount(0);
  await expect.poll(() => landOwners(page)).toEqual(owners('brittain-the-widows-election-settles-jw-davis'));
  // The card is gone, so focus moves to the land's answer, which now names the owners.
  await expect(page.locator('h1[tabindex="-1"]')).toBeFocused();
});

test("a husband's stop has no election to add", async ({ page }) => {
  await page.goto('./#/?family=jones-v-alexander');
  await expectReady(page);
  const card = page.locator('[data-stopped-death="nunnally-daughter"]');
  await expect(card).toBeVisible();
  // Both codes are on the card (spouse_not_covered and election_unknown), and no control.
  await expect(card.locator('code')).toHaveText(['spouse_not_covered', 'election_unknown']);
  await expect(card.getByRole('combobox', { name: 'Election' })).toHaveCount(0);
  await expect(page.locator('[data-election-fix]')).toHaveCount(0);
});

test('a date that answers a stop settles the death on save', async ({ page }) => {
  await page.goto('./#/?family=payton-v-johnson');
  await expectReady(page);
  const card = page.locator('[data-stopped-death="james-payton-sr"]');
  await expect(card).toBeVisible();
  // The card's "Both orders of death" panel arrives from the worker after the page is ready and
  // pushes Edit family down. A press that starts before it lands and ends after is no click, so
  // wait for both of its answers before pressing.
  await expect(card.locator('[data-both-ways="james-payton-sr"] .both-ways-branch')).toHaveCount(2);
  await page.getByRole('button', { name: 'Edit family' }).click();
  const sheet = page.getByRole('dialog', { name: 'Edit family' });
  await sheet.getByRole('tab', { name: 'Change a date' }).click();
  await sheet.getByLabel('Person', { exact: true }).selectOption('payton-other-child');
  await sheet.getByLabel('Date to change').selectOption('alive_on');
  await sheet.getByLabel('Date', { exact: true }).fill('1950-01-01');
  await sheet.getByRole('button', { name: 'Save and replay' }).click();
  await expect(page.getByText(/· Edited family/).first()).toBeVisible();
  await expect(card).toHaveCount(0);
  // Rena Payton now holds a share, so her 1950 death is tried. Her heirs aren't covered, so it
  // stops with its own reason, and Payton, Jr.'s 1970 death after it is not replayed.
  await expect(page.locator('[data-stopped-death]')).toHaveCount(2);
  await expect(page.locator('[data-stopped-death="rena-payton"] code')).toHaveText(['no_heirs_in_scope']);
  await expect(page.locator('[data-stopped-death="payton-jr"] code')).toHaveText(['earlier_death_refused']);
  await expect.poll(() => landOwners(page)).toEqual(owners('payton-the-other-child-known-alive-settles-james-payton-sr'));
});

import { readFileSync } from 'node:fs';
import { expect, test } from '@playwright/test';
import { parseExport } from '../../src/engine/verify';
import { expectAccessibleFromTop, expectReady } from './privacy';

// The 1863 law that decides the widow's election, as the engine exported it for Brittain.
const brittain = parseExport(readFileSync(new URL('../../../data/export/brittain-bros-v-davis.json', import.meta.url), 'utf8'));
const [cited] = brittain.deaths.find(({ person }) => person === 'jw-davis')!.code_quotes!;
const row = brittain.refusal_quotes!.find(({ era, id }) => era === cited!.era && id === cited!.quote_id)!;
const election = { sentence: cited!.sentence, cite: row.cite, url: row.url };

// A stop quotes the statute that decides it, where one does, between its reason and its fix: the
// 1899 court example with the widow's election left Unknown, as the film's W5 take shows it.
test("the form's stop quotes the law that decides the widow's election", async ({ page }, testInfo) => {
  // What the cards must read, as the engine wrote it.
  expect(election.sentence).toBe('If the wife elects to take Her dower, she has no farther interest in the realty.');
  await page.goto('./');
  await expectReady(page);
  await page.getByRole('button', { name: 'Start your own family', exact: true }).click();
  await page.getByRole('button', { name: 'Try the 1899 court death' }).click();
  await page.getByRole('button', { name: 'Work out shares', exact: true }).click();
  const card = page.locator('.own-family').getByRole('alert').filter({ hasText: 'election_unknown' });
  await expect(card).toBeVisible();
  const law = card.locator('[data-refusal-law]');
  await expect(law).toHaveCount(1);
  await expect(law.locator('q')).toHaveText(election.sentence);
  const source = law.getByRole('link', { name: election.cite, exact: true });
  await expect(source).toHaveAttribute('href', election.url);
  // Reason, then the law, then the fix: the film's lines are all still there, in that order.
  const lines = await card.locator(':scope > div > p').allTextContents();
  const reason = lines.findIndex((line) => line.startsWith('The record does not say whether the widow took dower'));
  expect(reason).toBeGreaterThanOrEqual(0);
  expect(lines[reason + 1]).toBe(`${election.sentence} ${election.cite}`);
  expect(lines[reason + 2]).toBe("Add the widow's election if the record states it.");
  // Inside the window at every width.
  const box = (await law.boundingBox())!;
  expect(box.x + box.width).toBeLessThanOrEqual(page.viewportSize()!.width);
  await expectAccessibleFromTop(page, testInfo);
});

// A court family's refused death on the land: Brittain's widow's election reason quotes its law.
test("the land's stop card quotes the law under the widow's election reason", async ({ page }, testInfo) => {
  await page.goto('./#/?family=brittain-bros-v-davis');
  await expectReady(page);
  const card = page.locator('[data-stopped-death="jw-davis"]');
  await expect(card).toBeVisible();
  const law = card.locator('[data-refusal-law]');
  await expect(law).toHaveCount(1);
  await expect(law.locator('q')).toHaveText(election.sentence);
  await expect(law.getByRole('link', { name: election.cite, exact: true })).toHaveAttribute('href', election.url);
  // It sits in the election reason's block, after that reason.
  const block = card.locator('.land-stop-reason').filter({ has: page.locator('[data-refusal-law]') });
  // The engine's own reason, naming him.
  await expect(block.locator('p').first()).toContainText('the widow of J. W. Davis took dower');
  const box = (await law.boundingBox())!;
  expect(box.x + box.width).toBeLessThanOrEqual(page.viewportSize()!.width);
  await expectAccessibleFromTop(page, testInfo);
});

// Jones's daughter left a husband the 1863 widow-only rule didn't cover, so the election quote would be
// loose: her card quotes no law, though it gives both reasons.
test("a stop whose spouse the rule doesn't cover quotes no law", async ({ page }) => {
  await page.goto('./#/?family=jones-v-alexander');
  await expectReady(page);
  const card = page.locator('[data-stopped-death="nunnally-daughter"]');
  await expect(card).toBeVisible();
  await expect(card.locator('.land-stop-reason')).toHaveCount(2);
  await expect(card.locator('[data-refusal-law]')).toHaveCount(0);
});

// The what-if panel cites the rule too: Brittain's death under the 1863 law stops on the widow's
// election, and the stop quotes that law, as the land's card does.
test("a what-if that stops quotes the law that decides it", async ({ page }, testInfo) => {
  await page.goto('./#/?family=brittain-bros-v-davis');
  await expectReady(page);
  await page.locator('details.what-if > summary').click();
  const form = page.locator('form.what-if-form');
  await form.getByLabel('Change').selectOption('era');
  await form.locator('select').nth(2).selectOption('ga-1863-widow-elects');
  await form.getByRole('button', { name: 'Try it', exact: true }).click();
  const stop = page.locator('.what-if-result').getByRole('alert');
  const law = stop.locator('[data-refusal-law]');
  await expect(law).toHaveCount(1);
  await expect(law.locator('q')).toHaveText(election.sentence);
  await expect(law.getByRole('link', { name: election.cite, exact: true })).toHaveAttribute('href', election.url);
  const box = (await law.boundingBox())!;
  expect(box.x + box.width).toBeLessThanOrEqual(page.viewportSize()!.width);
  await expectAccessibleFromTop(page, testInfo);
});

// A what-if's list of estates it leaves open quotes each reason's law too. A family typed in here:
// the parent's land goes to the son, whose widow made no election under the 1863 law, so his death
// stops in the family and again in the what-if, which moves the parent's death a day.
test("a what-if's open estates quote the law that leaves each open", async ({ page }, testInfo) => {
  await page.goto('./');
  await expectReady(page);
  await page.getByRole('button', { name: 'Start your own family', exact: true }).click();
  await page.getByLabel('First holder', { exact: true }).fill('Parent');
  await page.getByLabel('Tract name').fill('Home');
  await page.getByLabel('First holder share').fill('1/1');
  await page.getByLabel('Date of death or range').fill('1865-06-01');
  const heirs = page.getByRole('group', { name: 'Heirs', exact: true });
  for (const [index, [name, evidence, day]] of ([
    ['Son', 'died', '1870-06-01'], ['Widow', 'alive', '1900-01-01'], ['Grandchild', 'alive', '1900-01-01'],
  ] as const).entries()) {
    await heirs.getByRole('button', { name: 'Add an heir' }).click();
    const row = heirs.getByRole('group', { name: `Heir ${index + 1}`, exact: true });
    await row.getByLabel('Name or role').fill(name);
    await row.getByRole('combobox', { name: 'Survival evidence' }).selectOption(evidence);
    await row.getByLabel('Evidence date').fill(day);
  }
  await page.getByRole('button', { name: 'Add a marriage' }).click();
  const marriage = page.getByRole('group', { name: 'Marriage 1', exact: true });
  await marriage.getByRole('combobox', { name: 'Married to' }).selectOption({ label: 'Son' });
  await marriage.getByRole('combobox', { name: 'Surviving spouse' }).selectOption({ label: 'Widow' });
  await marriage.getByRole('combobox', { name: "Spouse's sex" }).selectOption('F');
  for (const [index, [child, parent]] of ([['Son', 'Parent'], ['Grandchild', 'Son']] as const).entries()) {
    await page.getByRole('button', { name: 'Add a child link' }).click();
    const link = page.getByRole('group', { name: `Child link ${index + 1}`, exact: true });
    await link.getByRole('combobox', { name: 'Child', exact: true }).selectOption({ label: child });
    await link.getByRole('combobox', { name: 'Parent', exact: true }).selectOption({ label: parent });
    await link.getByRole('combobox', { name: /^Is / }).selectOption('yes');
  }
  await page.getByRole('button', { name: 'Work out shares', exact: true }).click();
  await page.locator('details.what-if > summary').click();
  const form = page.locator('form.what-if-form');
  await form.getByLabel('Person').selectOption({ label: 'Parent (1865)' });
  await form.getByLabel('Change').selectOption('move');
  await form.getByLabel('Date of death').fill('1865-06-02');
  await form.getByRole('button', { name: 'Try it', exact: true }).click();
  const open = page.locator('.what-if-result .what-if-open > li').filter({ hasText: "Son's death is not worked out" });
  await expect(open).toHaveCount(1);
  const law = open.locator('[data-refusal-law]');
  await expect(law).toHaveCount(1);
  await expect(law.locator('q')).toHaveText(election.sentence);
  await expect(law.getByRole('link', { name: election.cite, exact: true })).toHaveAttribute('href', election.url);
  const box = (await law.boundingBox())!;
  expect(box.x + box.width).toBeLessThanOrEqual(page.viewportSize()!.width);
  await expectAccessibleFromTop(page, testInfo);
});

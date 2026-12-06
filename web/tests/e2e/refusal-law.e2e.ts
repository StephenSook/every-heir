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
  await expect(block.locator('p').first()).toContainText('widow took dower');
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

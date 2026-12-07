import { readFileSync } from 'node:fs';
import { expect, test } from '@playwright/test';
import { parseExport } from '../../src/engine/verify';
import { expectAccessibleFromTop, expectReady } from './privacy';

// The engine's line for what would settle the rest (to_settle.lines[0]), with each tract named as
// the page names it rather than by id, less its "It is refused for ..." clause, which names refusal
// codes: the page words the reasons itself, just above.
function engineLine(id: string) {
  const family = parseExport(readFileSync(new URL(`../../../data/export/${id}.json`, import.meta.url), 'utf8'));
  let line = family.to_settle!.lines[0];
  for (const { id: tract, name } of family.facts.tracts) line = line.replaceAll(` of ${tract}`, ` of ${name}`);
  const card = `${line.slice(0, line.indexOf(' It is refused for '))} ${line.slice(line.lastIndexOf('It holds '))}`;
  return { death: family.to_settle!.death, line, card };
}

const stopped = ['bell-v-carter', 'brittain-bros-v-davis', 'hughes-v-heard', 'jones-v-alexander', 'payton-v-johnson'];

test('each court family that stops says what would settle the rest, on its stop card', async ({ page }, testInfo) => {
  for (const id of stopped) {
    const { death, card } = engineLine(id);
    await page.goto('about:blank');
    await page.goto(`./#/?family=${id}`);
    await expectReady(page);
    const settle = page.locator(`[data-stopped-death="${death}"] [data-to-settle]`);
    // Labeled as the record's state: the card is on screen at every date.
    await expect(settle, id).toHaveText(`In the record: ${card}`);
    const box = (await settle.boundingBox())!;
    expect(box.x + box.width, id).toBeLessThanOrEqual(page.viewportSize()!.width);
  }
  // Brittain's: one reason, the widow's election, and the whole tract named.
  expect(engineLine('brittain-bros-v-davis').card).toBe('To settle the rest, settle the death of J. W. Davis. '
    + "It holds 1 of 1 owners' shares, the whole of the undivided half interest of J. W. Davis in a described tract of land.");
  await expectAccessibleFromTop(page, testInfo);
});

// The land's dates follow its worked-out deaths, so Jones's land stops at 1925, before her daughter's 1950
// death: the card states the record there, at her mother's 1924 death.
test("the land's card states the record on the land's own dates", async ({ page }) => {
  const { death, card } = engineLine('jones-v-alexander');
  await page.goto('./#/?family=jones-v-alexander&asof=1924-12-31');
  await expectReady(page);
  await expect(page.locator('.land-owners')).toHaveAttribute('data-holdings-asof', '1924-12-31');
  await expect(page.locator(`[data-stopped-death="${death}"] [data-to-settle]`)).toHaveText(`In the record: ${card}`);
});

// The worksheet reads its shares on its own date, so the line is there only from the refused death on,
// in the refused death's own section.
test("the worksheet's Facts still missing gives the line from the refused death on", async ({ page }) => {
  const brittain = engineLine('brittain-bros-v-davis');
  await page.goto('./#/worksheet?family=brittain-bros-v-davis&date=today');
  await expectReady(page);
  const missing = page.locator(`[data-worksheet-owner="${brittain.death}"] [data-missing-facts]`);
  await expect(missing).toContainText(brittain.card);
  // The reason is the engine's own message, naming him, once; the line adds no code.
  expect((await missing.innerText()).split('the widow of J. W. Davis took dower').length - 1).toBe(1);
  await expect(page.locator('[data-missing-facts]').filter({ hasText: brittain.card })).toHaveCount(1);
  await expect(missing).not.toContainText('election_unknown');
  // At her mother's 1924 death, Jones's daughter is alive and holds her third: no such line in her section.
  const jones = engineLine('jones-v-alexander');
  const daughter = page.locator(`[data-worksheet-owner="${jones.death}"] [data-missing-facts]`);
  await page.goto('about:blank');
  await page.goto('./#/worksheet?family=jones-v-alexander&asof=1924-12-31');
  await expectReady(page);
  await expect(page.locator('.worksheet-heading time').first()).toHaveAttribute('datetime', '1924-12-31');
  await expect(daughter).toBeVisible();
  await expect(daughter).not.toContainText(jones.card);
  await page.goto('about:blank');
  await page.goto('./#/worksheet?family=jones-v-alexander&date=today');
  await expectReady(page);
  await expect(daughter).toContainText(jones.card);
  await expect(page.locator('[data-missing-facts]').filter({ hasText: jones.card })).toHaveCount(1);
});

// An edit replays the family, and the export's line no longer describes it. The refused death's own
// reasons and fix stay: the edit settles that death again and it stops on the same reasons, in the
// engine's words, so he is still never a widow.
test('an edited family has no such line, and keeps its own reasons', async ({ page }) => {
  const { death, card } = engineLine('jones-v-alexander');
  await page.goto('./#/?family=jones-v-alexander');
  await expectReady(page);
  await expect(page.locator(`[data-stopped-death="${death}"] [data-to-settle]`)).toHaveText(`In the record: ${card}`);
  await page.getByRole('button', { name: 'Edit family' }).click();
  const sheet = page.getByRole('dialog', { name: 'Edit family' });
  await sheet.getByRole('tab', { name: 'Change a date' }).click();
  await sheet.getByLabel('Person', { exact: true }).selectOption('mollie-nunnally');
  await sheet.getByLabel('Date', { exact: true }).fill('1924-06-01');
  await sheet.getByRole('button', { name: 'Save and replay' }).click();
  await expect(page.getByText(/· Edited family/).first()).toBeVisible();
  const stop = page.locator(`[data-stopped-death="${death}"]`);
  await expect(stop).toBeVisible();
  await expect(page.locator('[data-to-settle]')).toHaveCount(0);
  await expect(stop).toContainText('the husband of that daughter (grantor to B. M. Jones) took dower');
  // A husband has no election under a widow-only rule (to_settle.NO_ELECTION_FIX).
  await expect(stop).toContainText("No election applies under this rule era, so adding one won't settle this death.");
  expect(await stop.innerText()).not.toMatch(/\bwidow(?!s\b)/i);
});

// The catalogue's sentence says "the widow"; Jones's daughter left a husband. The engine's own
// messages name him, so Jones's card and worksheet never call him a widow. ("This rule era covers
// widows only" is true, and stays.)
test("a court family's reasons name its people: Jones's spouse is a husband, never a widow", async ({ page }) => {
  const family = parseExport(readFileSync(new URL('../../../data/export/jones-v-alexander.json', import.meta.url), 'utf8'));
  const [, election] = family.to_settle!.messages;
  expect(election).toBe("the record does not say whether the husband of that daughter (grantor to B. M. Jones) took dower or a child's part");
  await page.goto('./#/?family=jones-v-alexander');
  await expectReady(page);
  const card = page.locator('[data-stopped-death="nunnally-daughter"]');
  await expect(card.locator('.land-stop-reason p').filter({ hasText: election }))
    .toHaveText(`The death of a daughter of Mollie Nunnally (the wife who died in 1950) is not worked out: ${election}.`);
  // Its fix names no widow either, where the catalogue's says "the widow's election": a husband has
  // no election under this rule, so the fix says none applies (to_settle.NO_ELECTION_FIX).
  expect(family.to_settle!.fixes).toEqual(["Check the spouse's sex in the record.", "No election applies under this rule era, so adding one won't settle this death."]);
  await expect(card).toContainText("No election applies under this rule era, so adding one won't settle this death.");
  expect(await card.innerText()).not.toMatch(/\bwidow(?!s\b)/i);
  await page.goto('about:blank');
  await page.goto('./#/worksheet?family=jones-v-alexander&date=today');
  await expectReady(page);
  // Her section's reasons: the sheet's law titles still name the 1863 rule ("the widow elects ..."),
  // which is the law, not a word about him.
  const missing = page.locator('[data-worksheet-owner="nunnally-daughter"] [data-missing-facts]');
  await expect(missing).toContainText(election);
  expect(await missing.innerText()).not.toMatch(/\bwidow(?!s\b)/i);
  expect(await missing.innerText()).toMatch(/covers widows only/);
});

import { readFileSync } from 'node:fs';
import { expect, test } from '@playwright/test';
import { parseExport } from '../../src/engine/verify';
import { expectAccessibleFromTop, expectReady } from './privacy';

const family = (id: string) => parseExport(readFileSync(new URL(`../../../data/export/${id}.json`, import.meta.url), 'utf8'));

// Bell's five children and Hughes's three each share one reason: the record shows no date after the
// death for any of them. The card says it once and names every one, with its fix and its code in
// plain sight, not one long sentence per person over a Details that opens to one line.
for (const [id, count] of [['bell-v-carter', 5], ['hughes-v-heard', 3]] as const) {
  test(`${id}'s stop card names the ${count} people who share a reason in one sentence`, async ({ page }, testInfo) => {
    const { to_settle: recorded, facts } = family(id);
    const decedent = facts.people.find(({ id: person }) => person === recorded!.death)!.name;
    const people = recorded!.messages.map((message) => /^the record does not show whether (.+) outlived /.exec(message)![1]);
    expect(people).toHaveLength(count);
    await page.goto(`./#/?family=${id}`);
    await expectReady(page);
    const card = page.locator(`[data-stopped-death="${recorded!.death}"]`);
    const reason = card.locator('.land-stop-reason > p').first();
    await expect(reason).toHaveText(new RegExp(`^${decedent}'s death is not worked out\\. For each of these ${count} people, `
      + `the record does not show whether they outlived ${decedent}: .+\\. No date places them alive, or dead, on a day after `
      + `${decedent}'s last possible death day\\.$`));
    // Every name, once, in that one sentence, and no list of sentences.
    const text = (await reason.textContent())!;
    for (const person of people) expect(text.split(person).length - 1, person).toBe(1);
    expect(text.split('the record does not show').length - 1).toBe(1);
    await expect(card.locator('.land-stop-messages li')).toHaveCount(0);
    // The fix, once, and the code inline with no Details to open.
    await expect(card.getByText(recorded!.fixes[0], { exact: true })).toHaveCount(1);
    await expect(card.locator('details')).toHaveCount(0);
    await expect(card.locator('[data-code-list]')).toHaveText('Code: survivorship_unclear');
    await expect(card.getByText('survivorship_unclear', { exact: true })).toBeVisible();
    // The card fits the page at any width.
    const box = (await card.boundingBox())!;
    expect(box.x + box.width).toBeLessThanOrEqual(page.viewportSize()!.width);
    await expectAccessibleFromTop(page, testInfo);
  });
}

// A card with two reasons shows each one's code under that reason, and a card whose reason a statute
// decides still quotes it, between the reason and the fix.
test("each reason's code sits under that reason, and the statute line stays", async ({ page }) => {
  await page.goto('./#/?family=jones-v-alexander');
  await expectReady(page);
  const jones = page.locator('[data-stopped-death="nunnally-daughter"]');
  await expect(jones.locator('.land-stop-reason')).toHaveCount(2);
  for (const [index, code] of ['spouse_not_covered', 'election_unknown'].entries()) {
    await expect(jones.locator('.land-stop-reason').nth(index).locator('[data-code-list]')).toHaveText(`Code: ${code}`);
  }
  await expect(jones.locator('details')).toHaveCount(0);

  const brittain = family('brittain-bros-v-davis');
  const [cited] = brittain.deaths.find(({ person }) => person === 'jw-davis')!.code_quotes!;
  await page.goto('./#/?family=brittain-bros-v-davis');
  await expectReady(page);
  const card = page.locator('[data-stopped-death="jw-davis"]');
  const block = card.locator('.land-stop-reason');
  await expect(block.locator('[data-refusal-law] q')).toHaveText(cited!.sentence);
  await expect(block).toContainText(brittain.to_settle!.fixes[0]);
  await expect(block.locator('[data-code-list]')).toHaveText('Code: election_unknown');
  // The code comes last in its block, after the fix and the election control.
  expect(await block.evaluate((element) => element.lastElementChild?.hasAttribute('data-code-list'))).toBe(true);
});

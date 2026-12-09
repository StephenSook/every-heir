import { readFileSync } from 'node:fs';
import { expect, test } from '@playwright/test';
import { parseExport } from '../../src/engine/verify';
import { expectAccessibleFromTop, expectReady } from './privacy';

const family = (id: string) => parseExport(readFileSync(new URL(`../../../data/export/${id}.json`, import.meta.url), 'utf8'));

// One line under the bar says how much of the land the record leaves stuck, in the engine's own
// fractions from to_settle, and what it waits on.
const lines = {
  'bell-v-carter': 'In the record, the whole of the land waits on whether these 5 people outlived Mary A. Carter.',
  'brittain-bros-v-davis': 'In the record, the whole of the undivided half interest of J. W. Davis in a described tract of land'
    + " waits on whether the widow of J. W. Davis took dower or a child's part.",
  'hughes-v-heard': 'In the record, the whole of the land waits on whether these 3 people outlived Tiskie Lindsey.',
  'payton-v-johnson': 'In the record, the whole of the land waits on whether the other adult child of James Payton, Sr., by a'
    + ' previous marriage outlived James Payton, Sr.',
};

test('each court family stopped at its first death says how much land waits, and on what', async ({ page }, testInfo) => {
  for (const [id, line] of Object.entries(lines)) {
    // The fraction is to_settle's own.
    const { num, den } = family(id).to_settle!.holds[0];
    expect(line, id).toContain(num === '1' && den === '1' ? 'the whole of ' : `${num}/${den} of `);
    await page.goto('about:blank');
    await page.goto(`./#/?family=${id}`);
    await expectReady(page);
    const shown = page.locator('[data-settles-most]');
    await expect(shown, id).toHaveText(line);
    // Under the bar, above the date controls.
    const bar = (await page.locator('.land-strip').first().boundingBox())!;
    expect((await shown.boundingBox())!.y, id).toBeGreaterThan(bar.y + bar.height);
  }
  for (const width of [320, 390]) {
    await page.setViewportSize({ width, height: 844 });
    await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth), { message: `${width}px` }).toBe(width);
  }
  await expectAccessibleFromTop(page, testInfo);
});

test("Jones's 1924 land shows the daughter's share without a waiting line or hatch", async ({ page }) => {
  await page.goto('./#/?family=jones-v-alexander');
  await expectReady(page);
  const owners = page.locator('[data-holdings-asof="1924-12-31"]');
  const daughter = owners.locator('[data-owner="nunnally-daughter"]');
  await expect(daughter.locator('strong')).toHaveText('1/3');
  await expect(daughter).not.toContainText('estate not worked out');
  await expect(page.locator('[data-settles-most]')).toHaveCount(0);
  await expect(page.locator('.land-strip [data-pattern="waiting"], .land-strip-waiting')).toHaveCount(0);
  await page.setViewportSize({ width: 320, height: 844 });
  await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBe(320);
});

test("Brittain's worksheet names the same interest as the waiting line", async ({ page }) => {
  await page.goto('./#/worksheet?family=brittain-bros-v-davis');
  await expectReady(page);
  await expect(page.locator('[data-settles-most] li')).toHaveText(
    lines['brittain-bros-v-davis'].replace(/^In the record, the /, 'The '),
  );
});

test('a family the record settles, or one edited here, has no such line', async ({ page }) => {
  await page.goto('./');
  await expectReady(page);
  await expect(page.locator('[data-settles-most]')).toHaveCount(0);
  await page.goto('about:blank');
  await page.goto('./#/?family=brittain-bros-v-davis');
  await expectReady(page);
  await expect(page.locator('[data-settles-most]')).toBeVisible();
  const card = page.locator('[data-stopped-death="jw-davis"]');
  await card.getByRole('combobox', { name: 'Election' }).selectOption({ label: "Child's part" });
  await card.getByRole('button', { name: 'Add election' }).click();
  await expect(page.getByText(/· Edited family/).first()).toBeVisible();
  await expect(page.locator('[data-settles-most]')).toHaveCount(0);
});

test("the worksheet lists what the most land waits on, naming each person the question is about", async ({ page }, testInfo) => {
  const bell = family('bell-v-carter');
  const people = bell.to_settle!.messages.map((message) => /^the record does not show whether (.+) outlived /.exec(message)![1]);
  await page.goto('./#/worksheet?family=bell-v-carter');
  await expectReady(page);
  const section = page.locator('[data-settles-most]');
  await expect(section.getByRole('heading', { level: 2 })).toHaveText('What the most land waits on');
  const item = section.locator('li');
  await expect(item).toHaveCount(1);
  await expect(item).toHaveText(/^The whole of the land waits on whether each of these people outlived Mary A\. Carter: .+\.$/);
  for (const person of people) await expect(item).toContainText(person);
  await expect(section).toContainText('Adding one fact can show that another is missing.');
  await expectAccessibleFromTop(page, testInfo);
  // Reed's record settles every death: no such section.
  await page.goto('about:blank');
  await page.goto('./#/worksheet');
  await expectReady(page);
  await expect(page.locator('[data-worksheet]')).toBeVisible();
  await expect(page.locator('[data-settles-most]')).toHaveCount(0);
});

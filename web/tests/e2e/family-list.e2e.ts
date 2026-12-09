import { readFileSync } from 'node:fs';
import { expect, test } from '@playwright/test';
import { parseExport } from '../../src/engine/verify';
import { expectAccessibleFromTop, expectReady } from './privacy';

const reed = parseExport(readFileSync(new URL('../../../data/export/reed-v-norman.json', import.meta.url), 'utf8'));
const children = new Set(reed.facts.child_of.map(({ child }) => child));

// On a phone the family is a list by generation, with no lines between the cards, so each child's card
// says whose child it is, just above the card. The desktop chart draws the lines instead.
test("on a phone each child's card names its parents", async ({ page }, testInfo) => {
  test.skip((page.viewportSize()?.width ?? 0) >= 900, 'The desktop chart draws the lines.');
  await page.goto('./');
  await expectReady(page);
  const family = page.getByRole('region', { name: 'Family', exact: true });
  await expect(family.locator('.family-list')).toBeVisible();
  const lines = family.locator('[data-child-of]');
  await expect(lines).toHaveCount(children.size);
  const card = (id: string) => family.locator(`button[data-person="${id}"]`);
  // J. C. Reed is the child of both; the Normans of Rachel; the grandchildren of Elizabeth.
  await expect(card('jc-reed')).toHaveAccessibleDescription('Child of J. J. Reed and Rachel Norman Reed');
  await expect(card('jb-norman')).toHaveAccessibleDescription('Child of Rachel Norman Reed');
  await expect(card('grandchild-1')).toHaveAccessibleDescription('Child of Elizabeth Norman Reed');
  await expect(card('jj-reed')).not.toHaveAttribute('aria-describedby');
  // The card's name stays its own, so the line doesn't change what a reader hears it called.
  await expect(card('jc-reed')).toHaveAccessibleName(/^J\. C\. Reed/);
  await expect(card('jc-reed')).not.toHaveAccessibleName(/Child of/);
  // Each line sits just above its own card, nearer it than the card before.
  for (const id of ['jc-reed', 'grandchild-1']) {
    const line = (await family.locator(`[data-child-of="${id}"]`).boundingBox())!;
    const box = (await card(id).boundingBox())!;
    expect(line.y + line.height, id).toBeLessThanOrEqual(box.y);
    expect(box.y - (line.y + line.height), id).toBeLessThan(8);
    expect(line.x, id).toBeGreaterThanOrEqual(box.x - 1);
  }
  // Each control beside a card stays in the card's row, clear of the next card.
  const plus = (await family.locator('[data-add-heir="elizabeth-norman-reed"]').boundingBox())!;
  const elizabeth = (await card('elizabeth-norman-reed').boundingBox())!;
  expect(plus.y).toBeGreaterThanOrEqual(elizabeth.y);
  expect(plus.y + plus.height).toBeLessThanOrEqual(elizabeth.y + elizabeth.height + 1);
  expect(plus.x).toBeGreaterThanOrEqual(elizabeth.x + elizabeth.width);
  for (const width of [320, 390]) {
    await page.setViewportSize({ width, height: 844 });
    await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth), { message: `${width}px` }).toBe(width);
  }
  await expectAccessibleFromTop(page, testInfo);
});

test('the desktop chart has no such lines: its lines join the cards', async ({ page }) => {
  test.skip((page.viewportSize()?.width ?? 0) < 900, 'The phone test above covers the list.');
  await page.goto('./');
  await expectReady(page);
  const family = page.getByRole('region', { name: 'Family', exact: true });
  await expect(family.locator('.family-chart')).toBeVisible();
  await expect(family.locator('[data-child-of]')).toHaveCount(0);
  await expect(family.locator('button[data-person="jc-reed"]')).not.toHaveAttribute('aria-describedby');
});

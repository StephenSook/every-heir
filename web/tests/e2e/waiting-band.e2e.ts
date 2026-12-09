import { readFileSync } from 'node:fs';
import { expect, test } from '@playwright/test';
import { parseExport } from '../../src/engine/verify';
import { expectAccessibleFromTop, expectReady } from './privacy';

const family = (id: string) => parseExport(readFileSync(new URL(`../../../data/export/${id}.json`, import.meta.url), 'utf8'));

// A family the record stops at its first death holds all its land in that estate: the whole bar is
// hatched as waiting and says which death it waits on, above the line it already gave.
for (const id of ['bell-v-carter', 'brittain-bros-v-davis', 'hughes-v-heard', 'payton-v-johnson']) {
  test(`${id}'s bar is hatched as waiting on its stopped death`, async ({ page }, testInfo) => {
    const { to_settle: found, facts } = family(id);
    const name = facts.people.find(({ id: person }) => person === found!.death)!.name;
    const death = /^[a-z]/.test(name) || /\)$/.test(name) ? `the death of ${name}` : `${name}'s death`;
    await page.goto(`./#/?family=${id}`);
    await expectReady(page);
    const strip = page.locator('.land-strip');
    await expect(strip).toHaveClass(/\bland-strip-waiting\b/);
    await expect(strip.locator('[data-waiting-on]')).toHaveText(`Waiting on ${death}.`);
    // The line it already gave stays its own line, under the label.
    await expect(strip.getByText(`${name} held the land. The split is not worked out.`, { exact: true })).toBeVisible();
    // The hatch is the waiting pattern, not an owner's.
    const hatch = await strip.evaluate((element) => getComputedStyle(element).backgroundImage);
    expect(hatch).toMatch(/^repeating-linear-gradient\(-45deg/);
    // The words sit on the page's own color, so they read over the hatch.
    for (const words of await strip.locator('p').all()) {
      expect(await words.evaluate((element) => getComputedStyle(element).backgroundColor)).toBe('rgb(244, 243, 235)');
    }
    await expectAccessibleFromTop(page, testInfo);
  });
}

// Reed's first screen is unchanged: every death is worked out, so nothing waits.
test("Reed's bar keeps its owners' patterns, with nothing hatched as waiting", async ({ page }) => {
  await page.goto('./');
  await expectReady(page);
  await expect(page.locator('.land-strip > [data-segment="owner"]').first()).toBeVisible();
  await expect(page.locator('[data-pattern="waiting"], .land-strip-waiting, [data-waiting-on]')).toHaveCount(0);
  const patterns = await page.locator('.land-strip > [data-segment]').evaluateAll((pieces) =>
    pieces.map((piece) => piece.getAttribute('data-pattern')));
  expect(patterns.every((pattern) => /^([012]|tail|unrecorded)$/.test(pattern!))).toBe(true);
});

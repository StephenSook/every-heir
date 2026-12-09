import { readFileSync } from 'node:fs';
import { expect, test } from '@playwright/test';
import { parseExport } from '../../src/engine/verify';
import { expectAccessibleFromTop, expectReady } from './privacy';

const family = (id: string) => parseExport(readFileSync(new URL(`../../../data/export/${id}.json`, import.meta.url), 'utf8'));

// For a record stopped at the first death, the full bar is hatched and names what it waits on.
for (const id of ['bell-v-carter', 'brittain-bros-v-davis', 'hughes-v-heard', 'payton-v-johnson']) {
  test(`${id}'s bar is hatched as waiting on its stopped death`, async ({ page }, testInfo) => {
    const { to_settle: found, facts } = family(id);
    const name = facts.people.find(({ id: person }) => person === found!.death)!.name;
    const death = /^[a-z]/.test(name) || /\)$/.test(name) ? `the death of ${name}` : `${name}'s death`;
    const interest = id === 'brittain-bros-v-davis' ? facts.tracts[0].name : undefined;
    await page.goto(`./#/?family=${id}`);
    await expectReady(page);
    const strip = page.locator('.land-strip');
    await expect(strip).toHaveClass(/\bland-strip-waiting\b/);
    await expect(strip.locator('[data-waiting-on]')).toHaveText(`Waiting on ${death}${interest ? ` for ${interest}` : ''}.`);
    const split = 'The split is not worked out.';
    await expect(strip.getByText(interest ? split : `${name} held the land. ${split}`, { exact: true })).toBeVisible();
    if (interest) {
      await page.setViewportSize({ width: 320, height: 844 });
      await expect(strip).not.toContainText('held the land');
      await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBe(320);
    }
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

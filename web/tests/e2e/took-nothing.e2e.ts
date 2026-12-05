import { readFileSync } from 'node:fs';
import { expect, test, type Page } from '@playwright/test';
import { expectAccessible, expectReady } from './privacy';

// The CLI's own "took nothing" lines (web/scripts/left-out-lines.py); the page starts each with a capital.
const cli = JSON.parse(readFileSync(new URL('../fixtures/left-out.json', import.meta.url), 'utf8')) as Record<string, Record<string, string[]>>;
const shown = (line: string) => line.charAt(0).toUpperCase() + line.slice(1);
const family = (page: Page) => page.getByRole('region', { name: 'Family', exact: true });

test("the family chart marks who took nothing at the step's death, in the CLI's words", async ({ page }, testInfo) => {
  await page.goto('./');
  await expectReady(page);
  // Reed opens on 1920, Rachel Norman Reed's death.
  const at = family(page).locator('[data-took-nothing-at="rachel-norman-reed"]');
  await expect(at.locator('p')).toHaveText("At Rachel Norman Reed's death");
  await expect(at.locator('li')).toHaveText(cli['reed-v-norman']['rachel-norman-reed'].map(shown));
  for (const person of ['elizabeth-norman-reed', 'jj-reed']) {
    await expect(family(page).locator(`[data-person="${person}"] [data-took-nothing-mark]`)).toHaveText('Took nothing');
  }
  await expect(family(page).locator('[data-took-nothing-mark]')).toHaveCount(2);
  await expectAccessible(page, testInfo);

  // A step back, at J. J. Reed's death, everyone in the record took a share or was not yet a relative.
  await page.getByRole('button', { name: 'Previous death', exact: true }).click();
  await expect(page.getByRole('slider', { name: 'Year' })).toHaveValue('1899');
  expect(cli['reed-v-norman']['jj-reed']).toEqual([]);
  await expect(family(page).locator('[data-took-nothing-at]')).toHaveCount(0);
  await expect(family(page).locator('[data-took-nothing-mark]')).toHaveCount(0);
});

test("Jones's 1924 step names the four whose line Mollie Nunnally's daughter took", async ({ page }) => {
  await page.goto('./#/?family=jones-v-alexander');
  await expectReady(page);
  const at = family(page).locator('[data-took-nothing-at="mollie-nunnally"]');
  await expect(at.locator('li')).toHaveText(cli['jones-v-alexander']['mollie-nunnally'].map(shown));
  await expect(family(page).locator('[data-took-nothing-mark]')).toHaveCount(4);
});

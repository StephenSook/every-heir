import { readFileSync } from 'node:fs';
import { expect, test } from '@playwright/test';
import { parseExport } from '../../src/engine/verify';
import { deathWhen } from '../../src/ui/land-context';
import { expectReady, READY_TIMEOUT } from './privacy';

const reed = parseExport(readFileSync(new URL('../../../data/export/reed-v-norman.json', import.meta.url), 'utf8'));
const names = new Map(reed.facts.people.map(({ id, name }) => [id, name]));
// What the line says for each settled death, from the record.
const lines = reed.deaths.filter(({ settled }) => settled).map((death) => {
  const person = reed.facts.people.find(({ id }) => id === death.person)!;
  const shares = death.shares.length <= 3
    ? `${new Intl.ListFormat('en-US').format(death.shares.map(({ heir, num, den }) => `${num}/${den} to ${names.get(heir)}`))}.`
    : `Shares passed to ${death.shares.length} heirs.`;
  return `${person.name} died ${deathWhen(person.died_from!, person.died_to!)}. ${shares}`;
});

// The line under the bar says, death by death, who died, when the record says, and where the shares went.
test('the line under the bar narrates each death through the replay, and the slider never moves', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'no-preference' });
  await page.goto('./');
  await expectReady(page);
  const caption = page.locator('[data-replay-caption]');
  // On the latest date it tells the latest death.
  await expect(caption).toHaveText(lines.at(-1)!);
  const slider = page.getByRole('slider', { name: 'Year' });
  // The slider's place in the page, not on the screen: reaching a button can scroll the page.
  const pageTop = () => slider.evaluate((input) => input.getBoundingClientRect().top + window.scrollY);
  const top = await pageTop();

  const firstYear = Number(await slider.evaluate((input: HTMLInputElement) => input.min));
  await page.getByRole('button', { name: `Replay from ${firstYear}`, exact: true }).click();
  // Each death in order.
  for (const line of lines) await expect(caption).toHaveText(line, { timeout: READY_TIMEOUT });
  await expect(page.getByRole('button', { name: `Replay from ${firstYear}`, exact: true })).toBeVisible({ timeout: READY_TIMEOUT });
  // Moving the date by hand moves the line with it, and the slider stays where it was.
  await page.getByRole('button', { name: 'Previous death' }).click();
  await expect(caption).toHaveText(lines[0]);
  expect(await pageTop()).toBeCloseTo(top, 0);
});

// Every death's line is laid in the box, so it keeps the tallest one's height and nothing is cut short.
test('the line keeps one height on every date and shows its whole text', async ({ page }) => {
  await page.goto('./');
  await expectReady(page);
  const box = page.locator('.replay-caption');
  const height = (await box.boundingBox())!.height;
  await page.getByRole('button', { name: 'Previous death' }).click();
  await expect(page.locator('[data-replay-caption]')).toHaveText(lines[0]);
  expect((await box.boundingBox())!.height).toBeCloseTo(height, 0);
  expect(await page.locator('[data-replay-caption]').evaluate((line) => line.scrollHeight <= line.clientHeight + 1)).toBe(true);
});

// On a 1440 x 900 laptop the line takes one row, so the first owner in the list is in full view
// when the page opens, as it was before the line existed.
test('on a laptop the line takes one row and the first owner row is in full view', async ({ page, viewport }) => {
  test.skip(!viewport || viewport.width < 900, 'Desktop layout only');
  await page.goto('./#/?asof=1920-12-31');
  await expectReady(page);
  await expect(page.locator('[data-holdings-asof="1920-12-31"]')).toBeVisible();
  const box = page.locator('.replay-caption');
  const lineHeight = await box.evaluate((element) => parseFloat(getComputedStyle(element).lineHeight));
  expect((await box.boundingBox())!.height).toBeLessThanOrEqual(lineHeight + 1);
  expect(await page.evaluate(() => window.scrollY)).toBe(0);
  await expect(page.locator('.land-owners [data-owner]').first().getByRole('button')).toBeInViewport({ ratio: 1 });
});

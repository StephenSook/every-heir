import { readFileSync } from 'node:fs';
import { expect, test } from '@playwright/test';
import { parseExport } from '../../src/engine/verify';
import { expectReady } from './privacy';

const reed = parseExport(readFileSync(new URL('../../../data/export/reed-v-norman.json', import.meta.url), 'utf8'));
const names = new Map(reed.facts.people.map(({ id, name }) => [id, name]));

// The replay says, death by death, who died, where the shares went and under which law.
test('the replay narrates each death from the record and keeps the last line when it ends', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'no-preference' });
  await page.goto('./');
  await expectReady(page);
  const caption = page.locator('[data-replay-caption]');
  await expect(caption).toHaveCount(0);

  const firstYear = Number(await page.getByRole('slider', { name: 'Year' }).evaluate((input: HTMLInputElement) => input.min));
  await page.getByRole('button', { name: `Replay from ${firstYear}`, exact: true }).click();
  await expect(caption).toHaveCount(1);
  // Each settled death, in order, with its year, its shares as the record lists them, and its law.
  for (const death of reed.deaths.filter(({ settled }) => settled)) {
    const person = reed.facts.people.find(({ id }) => id === death.person)!;
    const shares = death.shares.length <= 3
      ? `${new Intl.ListFormat('en-US').format(death.shares.map(({ heir, num, den }) => `${num}/${den} to ${names.get(heir)}`))}.`
      : `Shares passed to ${death.shares.length} heirs.`;
    await expect(caption).toHaveText(`${person.died_to!.slice(0, 4)}: ${person.name} died. ${shares} Law: Code of 1863 through the Code of 1933.`,
      { timeout: 20_000 });
  }
  // The replay ends on the last death and the line stays.
  await expect(page.getByRole('button', { name: `Replay from ${firstYear}`, exact: true })).toBeVisible({ timeout: 20_000 });
  await expect(caption).toContainText('Rachel Norman Reed died.');
  // Moving the date by hand ends the narration.
  await page.getByRole('button', { name: 'Previous death' }).click();
  await expect(caption).toHaveCount(0);
});

test('with reduced motion there is no replay, so no narration', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.goto('./');
  await expectReady(page);
  const firstYear = Number(await page.getByRole('slider', { name: 'Year' }).evaluate((input: HTMLInputElement) => input.min));
  await page.getByRole('button', { name: `Replay from ${firstYear}`, exact: true }).click();
  await expect(page.getByRole('slider', { name: 'Year' })).toHaveValue(String(firstYear));
  await expect(page.locator('[data-replay-caption]')).toHaveCount(0);
});

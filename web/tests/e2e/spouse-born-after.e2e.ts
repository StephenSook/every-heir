import { readFileSync } from 'node:fs';
import { expect, test } from '@playwright/test';
import { expectAccessibleFromTop, expectReady } from './privacy';

// The Edit sheet can move any person's birth. Moving the widow's birth after her husband's death
// (Frady v. Irvin: he died on 1971-04-28) must stop his death with spouse_born_after, since she
// can't have been married to him then. Reed can't show this: both spouses are recorded parents of
// J. C. Reed (born 1883), so child_born_before_parent refuses the move first.
test('a_spouse_born_after_the_death_stops_the_replay_with_its_reason', async ({ page }, testInfo) => {
  const catalogue = JSON.parse(readFileSync(new URL('../../../docs/refusals.json', import.meta.url), 'utf8')) as {
    refusals: { code: string; reason: string; fix: string }[];
  };
  const refusal = catalogue.refusals.find((row) => row.code === 'spouse_born_after')!;
  await page.goto('./#/?family=frady-v-irvin');
  await expectReady(page);
  await page.getByRole('button', { name: 'Edit family' }).click();
  const sheet = page.getByRole('dialog', { name: 'Edit family' });
  await sheet.getByRole('tab', { name: 'Change a date' }).click();
  await sheet.getByLabel('Person', { exact: true }).selectOption('frady-widow');
  await sheet.getByLabel('Date to change').selectOption('born');
  await sheet.getByLabel('Date', { exact: true }).fill('1972-01-01');
  await sheet.getByRole('button', { name: 'Save and replay' }).click();
  const stop = page.getByRole('alert').filter({ hasText: 'spouse_born_after' });
  await expect(stop).toContainText(refusal.reason);
  await expect(stop).toContainText(refusal.fix);
  await expectAccessibleFromTop(page, testInfo);
});

import { readFileSync } from 'node:fs';
import { expect, test } from '@playwright/test';
import { fillOwnFamily } from './own-family-fixture';
import { expectAccessibleFromTop, expectReady } from './privacy';

const rules = JSON.parse(readFileSync(new URL('../../../rules/georgia.json', import.meta.url), 'utf8')) as {
  eras: { id: string; title: string; from: string; to: string }[];
};

test('a 2026 death in a typed-in family settles under the 2022 rule', async ({ page }, testInfo) => {
  const death = '2026-03-01';
  const era = rules.eras.find(({ from, to }) => from <= death && death < to)!;
  expect(era.id).toBe('ga-ocga-53-2-1-2022');
  await page.goto('./');
  await expectReady(page);
  const { name, eligibility } = await fillOwnFamily(page, ' 2026');
  await page.getByLabel('Date of death or range').fill(death);
  const heirs = page.getByRole('group', { name: 'Heirs', exact: true });
  for (const index of [1, 2]) {
    await heirs.getByRole('group', { name: `Heir ${index}` }).getByLabel('Evidence date').fill('2026-06-01');
  }
  await eligibility.selectOption('yes');
  await page.getByRole('button', { name: 'Work out shares', exact: true }).click();
  await expect(page.locator('.land-case')).toContainText('Your family');
  await expect(page.getByRole('main').getByRole('alert')).toHaveCount(0);

  // One child and a spouse: the spouse shares equally with the child, never under 1/3.
  const owners = page.locator('.land-owners [data-owner]');
  await expect(owners).toHaveCount(2);
  for (const role of ['Spouse', 'Child']) {
    await expect(owners.filter({ hasText: name(role) })).toContainText('1/2');
  }
  await owners.filter({ hasText: name('Child') }).getByRole('button').click();
  const panel = page.locator('[data-share-path]');
  await expect(panel).toContainText(`${era.title}.`);
  await expectAccessibleFromTop(page, testInfo);
});

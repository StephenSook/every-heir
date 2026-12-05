import { readFileSync } from 'node:fs';
import { expect, test, type Page } from '@playwright/test';
import { parseExport } from '../../src/engine/verify';
import { landRows } from './edit-fixture';
import { fillOwnFamily } from './own-family-fixture';
import { expectAccessibleFromTop, expectReady } from './privacy';

const reed = parseExport(readFileSync(new URL('../../../data/export/reed-v-norman.json', import.meta.url), 'utf8'));
const roach = parseExport(readFileSync(new URL('../../../data/export/roach-v-roach.json', import.meta.url), 'utf8'));
const reedDate = '1920-12-31';
const opinionName = { name: 'From the opinion', exact: true };

async function expectNoOpinion(page: Page, ownerCount: number) {
  const buttons = landRows(page).getByRole('button');
  const panel = page.locator('[data-share-path]');
  expect(ownerCount).toBeGreaterThan(0);
  await expect(buttons).toHaveCount(ownerCount);
  for (const button of await buttons.all()) {
    await button.click();
    await expect(panel).toBeVisible();
    await expect(panel.getByRole('heading', opinionName)).toHaveCount(0);
    await panel.getByRole('button', { name: 'Close path' }).click();
    await expect(panel).toHaveCount(0);
  }
}

test('shows the opinion sentences only for the Reed court record', async ({ page }, testInfo) => {
  await page.emulateMedia({ reducedMotion: 'reduce' });
  const owners = landRows(page);
  const panel = page.locator('[data-share-path]');

  await test.step('Read every Reed owner panel', async () => {
    await page.goto(`./#/?asof=${reedDate}`);
    await expectReady(page);
    await expect(owners).toHaveAttribute('data-holdings-asof', reedDate);
    const holdings = reed.expected[reedDate];
    expect(holdings.length).toBeGreaterThan(0);
    await expect(owners.getByRole('listitem')).toHaveCount(holdings.length);
    for (const { owner } of holdings) {
      const { quote, evidence, cite, name } = reed.facts.people.find(({ id }) => id === owner)!;
      const sentences = [quote, ...Object.values(evidence ?? {}).flat()];
      const expected = sentences.filter((sentence, index) => sentence && sentences.indexOf(sentence) === index);
      expect(expected.length, owner).toBeGreaterThan(0);
      await owners.locator(`[data-owner="${owner}"]`).getByRole('button').click();
      await expect(panel.getByRole('heading', { name, exact: true })).toBeVisible();
      const opinion = panel.locator('[data-path-opinion]');
      await expect(opinion.getByRole('heading', opinionName)).toBeVisible();
      await expect(opinion.locator('[data-opinion-scan]')).toHaveText("Quoted as scanned, with the scan's own errors.");
      const quotes = opinion.locator('blockquote');
      await expect(quotes).toHaveCount(expected.length);
      expect(await quotes.allTextContents()).toEqual(expected);
      const citation = opinion.locator('cite');
      await expect(citation).toBeVisible();
      expect(await citation.textContent()).toBe(cite);
      await expect(opinion.getByRole('link')).toHaveCount(0);
      if (owner === 'jc-reed') await expectAccessibleFromTop(page, testInfo);
      await panel.getByRole('button', { name: 'Close path' }).click();
      await expect(panel).toHaveCount(0);
    }
  });

  await test.step('Check every Roach owner panel', async () => {
    await page.goto('./#/?family=roach-v-roach');
    await expectReady(page);
    const roachDate = Object.keys(roach.expected).sort().at(-1)!;
    await expect(owners).toHaveAttribute('data-holdings-asof', roachDate);
    await expectNoOpinion(page, roach.expected[roachDate].length);
  });

  await test.step('Check a family typed in from Reed', async () => {
    await page.goto(`./#/?asof=${reedDate}`);
    await expectReady(page);
    await expect(owners).toHaveAttribute('data-holdings-asof', reedDate);
    const { eligibility } = await fillOwnFamily(page);
    await eligibility.selectOption('yes');
    await page.getByRole('button', { name: 'Work out shares' }).click();
    await expect(page.locator('.land-case')).toContainText('Your family');
    await expectNoOpinion(page, 2);
  });
});

test('hides the opinion sentences after a Reed family edit', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.goto(`./#/?asof=${reedDate}`);
  await expectReady(page);
  await page.getByRole('button', { name: 'Add a late heir', exact: true }).click();
  await page.getByRole('dialog', { name: 'Add a late heir' }).getByRole('button', { name: 'Yes', exact: true }).click();
  await expect(page.locator('.land-case')).toContainText('Edited family');
  await landRows(page).locator('[data-owner="jc-reed"]').getByRole('button').click();
  const panel = page.getByRole('dialog', { name: 'J. C. Reed', exact: true });
  await expect(panel).toBeVisible();
  await expect(panel.getByRole('heading', opinionName)).toHaveCount(0);
});

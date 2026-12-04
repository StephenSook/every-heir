import { expect, test, type Page, type TestInfo } from '@playwright/test';
import { expectAccessible, expectReady } from './privacy';

function whatIf(page: Page) {
  return page.locator('details.what-if');
}

// axe reads any control that sits partly under the sticky header as too small. Check from the top of
// the page, once it stays there, so the check reads the page's own layout.
async function checkFromTop(page: Page, testInfo: TestInfo) {
  await page.waitForFunction(() => new Promise((resolve) => {
    window.scrollTo({ top: 0, behavior: 'instant' });
    setTimeout(() => resolve(window.scrollY === 0), 200);
  }));
  await expectAccessible(page, testInfo);
}

async function tryIt(page: Page, person: string, died?: [string, string?]) {
  const panel = whatIf(page);
  await panel.getByRole('combobox', { name: 'Person' }).selectOption({ label: person });
  if (died) {
    await panel.getByRole('combobox', { name: 'Change' }).selectOption({ label: 'Died on another date' });
    await panel.getByLabel('Date of death').fill(died[0]);
    await panel.getByLabel('End of range (optional)').fill(died[1] ?? '');
  } else {
    await panel.getByRole('combobox', { name: 'Change' }).selectOption({ label: 'No recorded death' });
  }
  await panel.getByRole('button', { name: 'Try it' }).click();
}

test('a what-if with no recorded death for Rachel Norman Reed keeps her half with her', async ({ page }, testInfo) => {
  await page.goto('./#/?asof=1920-12-31');
  await expectReady(page);
  const headline = await page.getByRole('heading', { level: 1 }).textContent();
  const panel = whatIf(page);
  await expect(panel).not.toHaveAttribute('open');
  await panel.locator('summary').click();
  await expect(panel.getByRole('combobox', { name: 'Person' }).locator('option'))
    .toHaveText(['J. J. Reed (1899)', 'Rachel Norman Reed (1920)']);

  await tryIt(page, 'Rachel Norman Reed (1920)');
  const result = panel.getByRole('region', { name: 'What-if result' });
  await expect(result.getByRole('heading', { level: 3 })).toHaveText('If Rachel Norman Reed had no recorded death');
  // Her eight heirs' shares go, and her half stays with her: nine owners change.
  await expect(result.getByRole('status')).toHaveText('9 owners change on December 31, 1920.');
  await expect(result.locator('[data-what-if-owner="jc-reed"] > *')).toHaveText(['J. C. Reed Changed', '5/8', '1/2']);
  await expect(result.locator('[data-what-if-owner="rachel-norman-reed"] > *'))
    .toHaveText(['Rachel Norman Reed Changed', 'None', '1/2']);
  await expect(result.locator('[data-what-if-owner="jb-norman"] > *')).toHaveText(['J. B. Norman Changed', '1/8', 'None']);
  await expect(result.locator('[data-what-if-owner="jc-reed"] .what-if-tag')).toHaveText('Changed');
  await expect(result.locator('tr[data-changed]')).toHaveCount(9);
  await expect(result.getByText('Tried on a copy. The family\'s land is unchanged.')).toBeVisible();

  // The family's own land does not move.
  await expect(page.getByRole('heading', { level: 1 })).toHaveText(headline!);
  await result.locator('summary', { hasText: 'Details' }).click();
  await expect(result.locator('[data-what-if-step]')).toHaveCount(0);
  // The family graph has the same size after the what-if as before it.
  await expect(result.locator('[data-what-if-graph]')).toHaveText(
    /^Copy, with the rule book loaded: \d+ nodes, \d+ relationships\. Family graph before: (\d+) nodes, (\d+) relationships\. After: \1 nodes, \2 relationships\.$/);
  await checkFromTop(page, testInfo);

  await result.getByRole('button', { name: 'Hide what-if result' }).click();
  await expect(result).toHaveCount(0);
});

test('a what-if that moves a death within the same law changes no share, and shows the statute for each', async ({ page }) => {
  await page.goto('./#/?asof=1920-12-31');
  await expectReady(page);
  await whatIf(page).locator('summary').click();
  await tryIt(page, 'Rachel Norman Reed (1920)', ['1921-06-01']);
  const result = whatIf(page).getByRole('region', { name: 'What-if result' });
  await expect(result.getByRole('heading', { level: 3 })).toHaveText('If Rachel Norman Reed died on June 1, 1921');
  await expect(result.getByRole('status')).toHaveText('No share changes on June 1, 1921.');
  await expect(result.locator('tr[data-changed]')).toHaveCount(0);
  await expect(result.locator('[data-what-if-owner="jc-reed"] > *')).toHaveText(['J. C. Reed', '5/8', '5/8']);
  await expect(result.locator('.what-if-tag')).toHaveCount(0);

  await result.locator('summary', { hasText: 'Details' }).click();
  const step = result.locator('[data-what-if-step="dj-norman"]');
  await expect(step).toContainText('a son of Rachel Norman Reed by her first marriage 1/4.');
  await expect(step.getByRole('link', { name: 'Source' })).toHaveAttribute('href', /^https:\/\//);
  await expect(result.locator('[data-what-if-step]')).toHaveCount(8);
});

test('a what-if that leaves land with someone whose estate the record does not work out says so', async ({ page }) => {
  await page.goto('./#/?asof=1920-12-31');
  await expectReady(page);
  await whatIf(page).locator('summary').click();
  // Dying in 1900, Rachel Norman Reed leaves a share to her daughter Elizabeth, who died in 1902.
  // The court record works out only J. J. Reed's and Rachel's estates, so Elizabeth's stays open.
  await tryIt(page, 'Rachel Norman Reed (1920)', ['1900-06-01']);
  const result = whatIf(page).getByRole('region', { name: 'What-if result' });
  await expect(result.getByRole('status'))
    .toHaveText('6 owners change on December 31, 1920. 1 estate is not worked out in the what-if.');
  const elizabeth = result.locator('[data-what-if-owner="elizabeth-norman-reed"]');
  await expect(elizabeth.locator('th .what-if-tag')).toHaveText('Changed');
  // The mark sits in the share it is about: the what-if's 1/8, not the empty Before.
  await expect(elizabeth.locator('td').nth(0)).toHaveText('None');
  await expect(elizabeth.locator('td').nth(1)).toHaveText('1/8 Estate not worked out');
  await expect(result.locator('.what-if-tag', { hasText: 'Estate not worked out' })).toHaveCount(1);
});

test('an estate already open before the what-if is marked in the Before share', async ({ page }) => {
  await page.goto('./#/?family=gigger-v-white');
  await expectReady(page);
  await whatIf(page).locator('summary').click();
  // The record works out the decedent's 1988 estate only; her husband died in 1994 holding 1/4.
  await tryIt(page, 'the decedent (mother of the appellants) (1988)');
  const result = whatIf(page).getByRole('region', { name: 'What-if result' });
  await expect(result.getByRole('status')).toHaveText('5 owners change on December 31, 1994.');
  const husband = result.locator('[data-what-if-owner="gigger-husband"] td');
  await expect(husband).toHaveText(['1/4 Estate not worked out', 'None']);
  await expect(result.locator('[data-what-if-owner="gigger-decedent"] td')).toHaveText(['None', '1/1']);
});

test('a what-if the law cannot work out is refused, with its reason', async ({ page }, testInfo) => {
  await page.goto('./#/?asof=1920-12-31');
  await expectReady(page);
  await whatIf(page).locator('summary').click();
  // Before J. J. Reed's death, he would be her surviving husband, and the 1863 law covers widows.
  await tryIt(page, 'Rachel Norman Reed (1920)', ['1897-06-01']);
  const refusal = whatIf(page).getByRole('alert');
  await expect(whatIf(page).getByRole('heading', { level: 3 })).toHaveText('If Rachel Norman Reed died on June 1, 1897');
  await expect(refusal.locator('strong')).toContainText('What if stopped');
  await expect(refusal.locator('code').first()).toHaveText('spouse_not_covered');
  await expect(refusal.getByText('About J. J. Reed').first()).toBeVisible();
  await expect(whatIf(page).getByRole('region', { name: 'What-if result' })).toHaveCount(0);
  await checkFromTop(page, testInfo);
  await refusal.getByRole('button', { name: 'Dismiss' }).click();
  await expect(whatIf(page).getByRole('alert')).toHaveCount(0);
  await expect(whatIf(page).getByRole('heading', { level: 3 })).toHaveCount(0);
});

test('a family with no worked-out death has no what-if', async ({ page }) => {
  await page.goto('./#/?family=bell-v-carter');
  await expectReady(page);
  await expect(page.getByRole('heading', { level: 1 })).toBeVisible();
  await expect(whatIf(page)).toHaveCount(0);
});

import { execFileSync } from 'node:child_process';
import { expect, test } from '@playwright/test';
import { expectAccessible, expectReady } from './privacy';

function cliReason(asof: string) {
  let output: string;
  try {
    output = execFileSync('uv', ['run', '--frozen', 'everyheir', 'holdings', '--family', 'reed-v-norman', '--asof', asof], {
      cwd: new URL('../../../', import.meta.url), encoding: 'utf8',
    });
  } catch (error) {
    const { status, stdout } = error as { status?: number; stdout?: string };
    // as_of_unclear has its own exit code, 3 (docs/refusals.md).
    if (status !== 3 || typeof stdout !== 'string') throw error;
    const prefix = `no owners on ${asof}: as_of_unclear: `;
    const line = stdout.split(/\r?\n/).findLast((line) => line.startsWith(prefix));
    if (!line) throw new Error(`CLI exited 3 without "${prefix}".\n${stdout}`, { cause: error });
    // The CLI names the person whose date range holds the date.
    return line.slice(prefix.length).split(' died in a date range')[0];
  }
  throw new Error(`Expected the CLI to exit 3.\n${output}`);
}

test('an unclear date refuses shares on Land and the worksheet', async ({ page, viewport }, testInfo) => {
  const asof = '1920-06-01';
  // The CLI refuses the same date for the same person; the card names them with their range and
  // gives the catalogue's reason and fix.
  expect(cliReason(asof)).toBe('Rachel Norman Reed');
  const lines = [
    'Rachel Norman Reed died between January 1, 1920 and December 31, 1920.',
    'The record gives a range for when a person who held a share died. It does not show whether the share had passed by the date you asked about.',
    'Ask about a date before the range or from its last day onward.',
  ];
  const fraction = /\b\d+\/\d+\b/;
  const main = page.getByRole('main');
  const card = main.getByRole('alert').filter({ hasText: 'as_of_unclear' });
  await page.goto(`./#/?asof=${asof}`);
  await expectReady(page);
  await expect(main.getByRole('heading', { level: 1 })).toHaveText('Shares are not known on this date.');
  // The share bar holds one plain line instead of an empty bordered box.
  const where = (viewport?.width ?? 0) < 900 ? 'See why below.' : 'See why on the right.';
  await expect(main.locator('.land-stage .land-strip')).toHaveJSProperty('innerText', `No shares on this date. ${where}`);
  await expect(card.locator('[data-refusal-codes]').getByText('as_of_unclear', { exact: true })).toHaveCount(1);
  await expect.poll(() => card.locator('p:not(.refusal-codes p)').allTextContents()).toEqual(lines);
  await expect(main.locator('[data-num]')).toHaveCount(0);
  await expect(main).not.toContainText(fraction);
  const strip = main.locator('.land-stage .land-strip');
  await expect(strip).toBeVisible();
  await expect(strip.locator('[data-segment="owner"], [data-segment="tail"]')).toHaveCount(0);
  const stripHeight = await strip.evaluate((element) => element.getBoundingClientRect().height);
  await expect(main.locator('.family-share, [data-share-path]')).toHaveCount(0);
  await expectAccessible(page, testInfo);

  // Move off the date first: the slider is pressed only once the page has settled on its route.
  const slider = main.getByRole('slider', { name: 'Year' });
  await slider.press('ArrowRight');
  await expect(slider).toHaveValue('1921');
  await expect(slider).toBeFocused();
  const owner = main.locator('.land-owners [data-num] button').first();
  await expect(owner).toBeVisible();
  await expect(card).toHaveCount(0);
  expect(await strip.evaluate((element) => element.getBoundingClientRect().height)).toBe(stripHeight);

  if (viewport && viewport.width >= 900) {
    await owner.click();
    const path = main.locator('[data-share-path]');
    await expect(path).toBeVisible();
    await slider.press('Home');
    // The first year is the start, before any recorded death, with no unclear date to refuse.
    await expect(main.locator('.land-case').getByText('Before any recorded death', { exact: true })).toBeVisible();
    await expect(card).toHaveCount(0);
    // The open path stays, as it does on any date its owner held nothing: before any death, the
    // first holder held the whole tract.
    await expect(path).toContainText('No recorded share on this date.');
    await expect(main.locator('.land-owners [data-owner="jj-reed"]')).toContainText('1/1');
    await expect(slider).toBeFocused();
  }

  // The worksheet for the unclear date shows the same card and prints no shares.
  // The address still reads this date, so leave it first; coming back applies the date again. The
  // test waits for the other page before coming back, so the page sees each address change on its
  // own rather than two set in one step.
  await page.evaluate(() => { location.hash = '#/check'; });
  await expect(page.getByText('Compare court figures', { exact: true })).toBeVisible();
  await page.evaluate((date) => { location.hash = `#/?asof=${date}`; }, asof);
  await expect(main.getByRole('heading', { level: 1 })).toHaveText('Shares are not known on this date.');
  await expect(card.locator('p').first()).toHaveText(lines[0]);
  // No count while shares are not known: "(0)" would read as nobody needing to sign.
  await page.locator('.signature-opener, .signatures > summary', { hasText: /^Whose signature$/ }).click();
  await expect(page.locator('.signature-table')).toHaveCount(0);
  const signatures = page.locator('.signatures');
  await expect(signatures.locator('p')).toHaveText(['Not known on this date.']);
  await expect(signatures).not.toContainText('(0)');
  await page.locator('.signatures').getByRole('link', { name: 'Print worksheet', exact: true }).click();
  await expect(page).toHaveURL(/#\/worksheet$/);
  // The worksheet is a record to print, so its card shows the code itself.
  await expect(card.getByText('as_of_unclear', { exact: true })).toBeVisible();
  await expect.poll(() => card.locator('p').allTextContents()).toEqual(lines);
  await expect(main.getByRole('table', { name: 'Owner shares', includeHidden: true })).toHaveCount(0);
  await expect(main.locator('[data-worksheet-owner]')).toHaveCount(0);
  await expect(main.getByRole('button', { name: /Print/, includeHidden: true })).toHaveCount(0);
  await expect(main).not.toContainText(fraction);
});

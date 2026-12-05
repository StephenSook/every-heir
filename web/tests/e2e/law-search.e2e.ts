import { expect, test, type Page } from '@playwright/test';
import { expectAccessibleFromTop, expectReady } from './privacy';

function lawSearch(page: Page) {
  return page.getByRole('search', { name: 'Search the law' });
}

async function search(page: Page, words: string) {
  const box = lawSearch(page);
  await box.getByRole('searchbox', { name: 'Words' }).fill(words);
  await box.getByRole('button', { name: 'Search' }).click();
}

test('the law can be searched by its own words, each match with its statute line and source', async ({ page, browserName }, testInfo) => {
  await page.goto('./#/check');
  await expectReady(page);
  const section = page.locator('section.law-search');
  await expect(section.getByRole('heading', { level: 2 })).toHaveText('Search the law');
  const status = section.locator('[role="status"]');

  // A hyphenated term is sent as its two words, as the engine's search.py sends it.
  await search(page, 'half-blood');
  await expect(status).toHaveText('2 matches for half blood.');
  const matches = section.locator('[data-law-match]');
  await expect(matches).toHaveCount(2);
  await expect(matches.nth(0)).toHaveAttribute('data-law-match', 'ga-ocga-53-2-1/half-blood');
  await expect(matches.nth(0).locator('.law-covers')).toHaveText('For deaths on or after January 1, 1998 and before July 1, 2022');
  await expect(matches.nth(1).locator('.law-covers')).toHaveText('For deaths on or after July 1, 2022 and before January 1, 2027');
  const first = matches.nth(0);
  await expect(first.getByRole('link', { name: 'O.C.G.A. 53-2-1(b)(2)' })).toHaveAttribute('href', /^https:\/\//);
  await expect(first.locator('blockquote[data-quote-key]')).toContainText('The half-blood, whether on the maternal or paternal side');
  // Firefox loses the tab whenever axe-core 4.14.1 runs after the worker has answered a law search:
  // Playwright's build crashes its content process (signal 11), and stock Firefox 161.0.1 closes the
  // page. It happens with the matches removed from the page, with the store freed after each search,
  // and with the worker's memory at 19 MB; typing without searching does not do it. Without axe,
  // stock Firefox 161.0.1 ran five searches, sat 30 s and searched again with no crash (2026-12-04),
  // as Playwright's build did. The markup is the same in every engine, so Chromium and WebKit check it.
  if (browserName !== 'firefox') await expectAccessibleFromTop(page, testInfo);

  // A quote under a rule the engine never settles under says so.
  await search(page, "widow's");
  await expect(status).toHaveText('2 matches for widow.');
  await expect(matches.nth(0).locator('.law-covers')).toHaveText('For deaths on or after April 8, 1968 and before July 1, 1969. Not used to settle: rule_date_disputed');
  await expect(matches.nth(1).locator('.law-covers')).toHaveText('For deaths on or after July 1, 1969 and before November 1, 1982');
  await expect(matches.nth(0).getByRole('link', { name: 'Seymour v. Presley, 239 Ga. 572 (1977)' }))
    .toHaveAttribute('href', /^https:\/\/static\.case\.law\//);

  // Nothing worth searching, and a word no quote holds.
  await search(page, 'a');
  await expect(status).toHaveText('Type a word of two or more letters.');
  await expect(matches).toHaveCount(0);
  await search(page, 'telephone');
  await expect(status).toHaveText('No match for telephone.');
  await expect(matches).toHaveCount(0);

  // Relate reads an uppercase AND as an operator. Sent as typed, "WIDOW AND" stopped the parser and
  // the page said the search did not run. Sent lowercase, it finds what "widow" finds.
  await search(page, 'WIDOW AND');
  await expect(status).toHaveText('2 matches for widow and.');
  await expect(matches).toHaveCount(2);
  await expect(section.getByText('The search did not run.')).toHaveCount(0);
});

test('a long search word wraps and the page keeps its width', async ({ page }) => {
  await page.goto('./#/check');
  await expectReady(page);
  const word = 'w'.repeat(300);
  await search(page, word);
  const status = page.locator('section.law-search [role="status"]');
  await expect(status).toHaveText(`No match for ${word}.`);
  expect(await status.evaluate((element) => element.scrollWidth <= element.clientWidth)).toBe(true);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
});

import { expect, test, type Request } from '@playwright/test';
import { expectReady } from './privacy';

test('the Judge box reads the land graph, recovers from an error and refuses a write', async ({ context, page }) => {
  const requests: Request[] = [];
  context.on('request', (request) => requests.push(request));
  const date = '1919-12-31';
  const landRoute = `#/?asof=${date}`;
  await page.goto(`./${landRoute}`);
  await expectReady(page);
  const land = page.locator('.land-owners');
  const landRows = land.locator('[data-owner]');
  await expect(land).toHaveAttribute('data-holdings-asof', date);
  const reed = land.locator('[data-owner="jc-reed"]');
  await expect(reed).toBeVisible();
  const count = await landRows.count();
  const num = await reed.getAttribute('data-num');
  const den = await reed.getAttribute('data-den');
  expect(num).toMatch(/^\d+$/);
  expect(den).toMatch(/^\d+$/);

  await page.evaluate(() => { location.hash = '#/judge'; });
  const ask = page.getByRole('region', { name: 'Ask the graph', exact: true });
  const query = ask.getByRole('textbox', { name: 'Cypher query', exact: true });
  const run = ask.getByRole('button', { name: 'Run', exact: true });
  const results = ask.getByRole('region', { name: 'Results', exact: true });
  await expect(query).toBeVisible();
  const requestCount = requests.length;
  const judgeUrl = page.url();
  const storage = () => page.evaluate(() => ({ local: { ...localStorage }, session: { ...sessionStorage } }));
  const beforeStorage = await storage();

  await ask.getByRole('button', { name: /^Who owns what share/ }).click();
  await expect(ask.getByLabel('$as_of', { exact: true })).toHaveValue(date);
  await run.press('Enter');
  const reedCells = results.getByRole('row').filter({ hasText: 'J. C. Reed' }).getByRole('cell');
  await expect(reedCells.nth(2)).toHaveText(num!);
  await expect(reedCells.nth(3)).toHaveText(den!);

  await query.fill('this is not cypher');
  await run.click();
  await expect(results.getByRole('alert')).toContainText('syntax error');

  await ask.getByRole('button', { name: /^Which deaths are on record/ }).click();
  await run.click();
  await expect(results.getByRole('row').filter({ hasText: 'J. J. Reed' })).toBeVisible();

  await query.fill("MATCH (t:Tract {id: 'reed-premises'}) CREATE (:Person {id: 'ask-test-only', name: 'Extra owner'})-[:HELD {num: 1, den: 1}]->(t)");
  await run.click();
  await expect(results.getByRole('alert')).toContainText('read-only');
  expect(page.url()).toBe(judgeUrl);
  expect(await storage()).toEqual(beforeStorage);
  expect(requests.slice(requestCount).map((request) => request.url())).toEqual([]);

  // Move the date and move back so the land reads the same graph again.
  await page.evaluate(() => { location.hash = '#/?asof=1920-12-31'; });
  await expect(land).toHaveAttribute('data-holdings-asof', '1920-12-31');
  await page.evaluate((hash) => { location.hash = hash; }, landRoute);
  await expect(land).toHaveAttribute('data-holdings-asof', date);
  await expect(landRows).toHaveCount(count);
});

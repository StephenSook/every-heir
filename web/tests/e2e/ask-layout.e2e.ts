import { expect, test, type Page } from '@playwright/test';
import { expectAccessibleFromTop, expectReady } from './privacy';

// Reed's owner routes on the last date: eight owners, each with its steps and its route, which drew a
// 743 px graph in a 359 px box beside a 2,162 px table in a 717 px box.
async function ownerRoutes(page: Page) {
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.goto('./#/judge?asof=1920-12-31');
  await expectReady(page);
  const ask = page.getByRole('region', { name: 'Ask the graph', exact: true });
  const results = ask.getByRole('region', { name: 'Results', exact: true });
  await expect(results.getByRole('status')).toHaveText('8 rows shown.');
  await ask.getByRole('button', { name: /^How do the records link each owner/ }).click();
  const table = results.getByRole('table', { name: 'Results', exact: true });
  await expect(table.getByRole('columnheader', { name: 'route', exact: true })).toBeVisible();
  return { ask, results, table, box: results.getByRole('group', { name: 'Query result table' }) };
}

const sizes = (page: Page) => page.evaluate(() => {
  const merged = document.querySelector<HTMLElement>('.ask-merged-path');
  const table = document.querySelector<HTMLElement>('.ask-table')!;
  const results = document.querySelector<HTMLElement>('.ask-path-results')!;
  return {
    results: results.clientWidth,
    merged: merged && { shown: merged.clientWidth, inside: merged.scrollWidth, drawing: merged.querySelector('svg')!.getBoundingClientRect().width },
    table: { shown: table.clientWidth, inside: table.scrollWidth },
    page: { viewport: document.documentElement.clientWidth, inside: document.documentElement.scrollWidth },
  };
});

test('on a desktop the graph takes the full width above the table, and the table fits', async ({ page }, testInfo) => {
  test.skip((page.viewportSize()?.width ?? 0) < 900, 'The phone test below covers a narrow screen.');
  const { ask, results, table, box } = await ownerRoutes(page);
  // Each path's drawing sits above the table, not beside it.
  const drawings = results.locator('.ask-path-drawings');
  await expect(drawings.getByRole('img')).toHaveCount(3);
  expect((await drawings.boundingBox())!.y + (await drawings.boundingBox())!.height).toBeLessThanOrEqual((await box.boundingBox())!.y);

  await ask.getByRole('button', { name: 'Draw as one graph', exact: true }).click();
  const merged = results.getByRole('group', { name: 'Merged path drawing' });
  await expect(merged.getByRole('img')).toHaveCount(1);
  const measured = await sizes(page);
  // The box is as wide as the results, and the graph fits in it whole.
  expect(measured.merged!.shown).toBe(measured.results);
  expect(measured.merged!.drawing).toBeLessThanOrEqual(measured.merged!.shown);
  expect(measured.merged!.inside).toBeLessThanOrEqual(measured.merged!.shown + 1);
  // The table fits too: its steps and route wrap in their cells, and the ids stay whole.
  expect(measured.table.inside).toBeLessThanOrEqual(measured.table.shown + 1);
  expect(measured.page.inside).toBe(measured.page.viewport);
  await expect(results.locator('.ask-scroll-hint')).toHaveCount(0);
  await expect(merged).not.toHaveAttribute('aria-describedby');
  const firstRow = table.locator('tbody tr').first();
  for (const column of [4, 5]) {
    const cell = firstRow.locator(`td:nth-child(${column})`);
    expect((await cell.boundingBox())!.height, `column ${column}`).toBeGreaterThan(40);
  }
  for (const id of await table.locator('tbody td:nth-child(1)').allTextContents()) {
    const cell = table.getByRole('link', { name: id, exact: true });
    expect((await cell.boundingBox())!.height, id).toBeLessThan(32);
  }
  await expectAccessibleFromTop(page, testInfo);
});

test('on a phone the graph scrolls inside its box and says so, and the page itself never scrolls sideways', async ({ page }, testInfo) => {
  test.skip((page.viewportSize()?.width ?? 0) >= 900, 'The desktop test above covers a wide screen.');
  const { ask, results, box } = await ownerRoutes(page);
  await ask.getByRole('button', { name: 'Draw as one graph', exact: true }).click();
  const merged = results.getByRole('group', { name: 'Merged path drawing' });
  await expect(merged.getByRole('img')).toHaveCount(1);
  // The graph is wider than a phone, so a line says to scroll it, and the box names that line.
  const graphHint = results.getByText('Scroll sideways to see the whole graph.', { exact: true });
  await expect(graphHint).toBeVisible();
  await expect(merged).toHaveAccessibleDescription('Scroll sideways to see the whole graph.');
  await expect(box).toHaveAccessibleDescription('Scroll sideways to see every column.');
  const measured = await sizes(page);
  expect(measured.merged!.inside).toBeGreaterThan(measured.merged!.shown);
  expect(measured.page.inside).toBe(measured.page.viewport);
  // Back to each path: the drawings fit the phone, so their hint goes.
  await ask.getByRole('button', { name: 'Draw each path', exact: true }).click();
  await expect(graphHint).toHaveCount(0);
  await expectAccessibleFromTop(page, testInfo);
});

import { execFileSync } from 'node:child_process';
import { readFileSync } from 'node:fs';
import { expect, test, type Page } from '@playwright/test';
import { expectedHoldings, parseExport } from '../../src/engine/verify';
import { expectAccessible, expectReady } from './privacy';

const reed = parseExport(readFileSync(new URL('../../../data/export/reed-v-norman.json', import.meta.url), 'utf8'));
const asof = Object.keys(reed.expected).sort().at(-1)!;
const holdings = expectedHoldings(reed, asof);
const names = new Map(reed.facts.people.map(({ id, name }) => [id, name]));

function shareButton(page: Page, owner: string) {
  return page.locator(`[data-owner="${owner}"]`).getByRole('button');
}

test('jc_reed_has_two_lines_summing_to_five_eighths', async ({ page, viewport }, testInfo) => {
  const errors: string[] = [];
  page.on('pageerror', (error) => errors.push(error.message));
  await page.goto('./');
  await expectReady(page);
  const family = page.getByRole('region', { name: 'Family' });
  const card = family.getByRole('button', { name: /J\. C\. Reed/ });
  await card.click();

  const panel = page.locator('[data-share-path]');
  await expect(panel.getByRole('heading', { name: names.get('jc-reed') })).toBeVisible();
  const holding = holdings.find(({ owner }) => owner === 'jc-reed')!;
  expect([holding.num, holding.den, holding.paths]).toEqual([5n, 8n, 2n]);
  const direct = reed.deaths[0].shares.find(({ heir }) => heir === 'jc-reed')!;
  const viaRachel = reed.deaths[1].shares.find(({ heir }) => heir === 'jc-reed')!;
  expect([direct.num, direct.den, viaRachel.num, viaRachel.den]).toEqual(['1', '2', '1', '4']);
  await expect(panel.locator('[data-line-product]')).toHaveText(['1/2', '1/8']);
  await expect(panel.locator('[data-path-sum]')).toHaveText('1/2 + 1/8 = 5/8');
  expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBe(0);
  expect(errors).toEqual([]);
  await expectAccessible(page, testInfo);
  if (viewport && viewport.width <= 899) await page.keyboard.press('Escape');
  else await panel.getByRole('button', { name: 'Close path' }).click();
  await expect(panel).toHaveCount(0);
  await expect(card).toBeFocused();

  await page.getByRole('button', { name: 'Previous death' }).click();
  await expect(shareButton(page, 'jc-reed')).toHaveText('J. C. Reed1/2');
  await card.click();
  await expect(panel.locator('[data-line-product]')).toHaveText(['1/2']);
  await expect(panel.locator('[data-path-step]')).toHaveCount(1);
  await panel.getByRole('button', { name: 'Close path' }).click();

  await page.getByRole('slider', { name: 'Year' }).press('Home');
  const holder = reed.facts.held[0].person;
  await shareButton(page, holder).click();
  await expect(panel.getByText('Original holding from the court record.')).toBeVisible();
  await expect(panel.locator('[data-path-step]')).toHaveCount(0);
});

function committedStatutes() {
  const code = `
import json
from pathlib import Path
from everyheir.store import content
nodes = [json.loads(row).get("node") for row in content(Path("data/every-heir.rl"))]
print(json.dumps({n["props"]["id"]: n["props"] for n in nodes if n and "Quote" in n["labels"]}))
`;
  return JSON.parse(execFileSync('uv', ['run', '--frozen', 'python', '-I', '-c', code], {
    cwd: new URL('../../../', import.meta.url), encoding: 'utf8',
  })) as Record<string, { text: string; url: string; sha256: string }>;
}

test('every_step_shows_a_statute_line', async ({ page }, testInfo) => {
  const sourceNodes = committedStatutes();
  const quotes = new Map(reed.quotes.map((quote) => [`${quote.era}/${quote.id}`, quote]));
  expect(reed.quotes.some(({ text, reading_text }) => text !== reading_text)).toBe(true);
  await page.goto('./');
  await expectReady(page);
  for (const holding of holdings) {
    await shareButton(page, holding.owner).click();
    const panel = page.locator('[data-share-path]');
    await expect(panel.getByRole('heading', { name: names.get(holding.owner) })).toBeVisible();
    await expect(panel.locator('[data-line-product]')).toHaveCount(Number(holding.paths));
    const steps = panel.locator('[data-path-step]');
    expect(await steps.count(), holding.owner).toBeGreaterThan(0);
    for (const step of await steps.all()) {
      const from = await step.getAttribute('data-from');
      const to = await step.getAttribute('data-to');
      const death = reed.deaths.find(({ person }) => person === from)!;
      const share = death.shares.find(({ heir }) => heir === to)!;
      const k = `${death.era}/${share.quote_id}`;
      const quote = quotes.get(k)!;
      expect(quote, k).toBeDefined();
      const line = step.locator(`[data-quote-key="${k}"]`);
      await expect(line).toHaveAttribute('cite', quote.url);
      expect(await line.textContent(), k).toBe(quote.reading_text);
      await expect(step.getByRole('link', { name: quote.cite, exact: true })).toHaveAttribute('href', quote.url);
      const scanned = step.locator('[data-scanned-text]');
      await expect(scanned).toBeHidden();
      await step.getByText('Text as scanned', { exact: true }).click();
      await expect(scanned).toBeVisible();
      expect(await scanned.textContent(), k).toBe(quote.text);
      await step.getByText('Text as scanned', { exact: true }).click();
    }
    if (holding.owner === 'jc-reed') {
      const first = steps.first();
      const key = (await first.locator('[data-quote-key]').getAttribute('data-quote-key'))!;
      await first.getByRole('button', { name: 'Show query' }).click();
      await expect(first).toContainText(sourceNodes[key].sha256.slice(0, 12));
      await expect(first).toContainText('write_shares.cypher');
      await expectAccessible(page, testInfo);
    }
    await panel.getByRole('button', { name: 'Close path' }).click();
    await expect(panel).toHaveCount(0);
  }
});

test('holdings_query_uses_the_bundled_source_and_actual_parameters', async ({ page }, testInfo) => {
  const expected = readFileSync(new URL('../../../cypher/holdings.cypher', import.meta.url), 'utf8');
  const owner = 'jc-reed';
  const tract = holdings.find((row) => row.owner === owner)!.tract;
  for (const date of ['1919-12-31', asof]) {
    await page.goto(`./#/owner/${owner}?asof=${date}`);
    await expectReady(page);
    await expect(page.locator(`[data-holdings-asof="${date}"]`)).toBeAttached();
    const panel = page.locator('[data-share-path]');
    const trigger = panel.getByText('How the graph worked this out', { exact: true });
    const source = panel.locator('[data-holdings-query]');
    await expect(trigger).toBeVisible();
    await expect(source).toHaveCount(1);
    await expect(source).toBeHidden();
    await trigger.click();
    await expect(source).toBeVisible();
    expect(await source.textContent()).toBe(expected);
    const params = await panel.locator('[data-holdings-params]').textContent();
    expect(JSON.parse(params!)).toEqual({ tract, as_of: date });
    await expect(panel.getByText(`Owner in the result: ${owner}`, { exact: true })).toBeVisible();
  }
  await expectAccessible(page, testInfo);
});

test('holdings_query_reports_relate_version_row_count_and_time', async ({ page }) => {
  const date = '1920-12-31';
  await page.goto(`./#/owner/jc-reed?asof=${date}`);
  await expectReady(page);
  const list = page.locator(`[data-holdings-asof="${date}"]`);
  await expect(list).toBeVisible();
  const rowCount = await list.locator('[data-owner]').count();
  expect(rowCount).toBeGreaterThan(0);

  const panel = page.locator('[data-share-path]');
  const format = /^Relate (\S+) ran this query in this tab: (\d+) rows in (\d+(?:\.\d+)?) ms$/;
  const receipt = panel.getByText(format);
  await expect(receipt).toBeHidden();
  await panel.getByText('How the graph worked this out', { exact: true }).click();
  await expect(receipt).toBeVisible();

  const [, version, rows, queryMs] = format.exec(await receipt.innerText()) ?? [];
  expect(version).toBe(reed.relate_version);
  expect(Number(rows)).toBe(rowCount);
  expect(Number(queryMs)).toBeGreaterThan(0);
});

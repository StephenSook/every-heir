import { execFileSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { readFileSync } from 'node:fs';
import { expect, test } from '@playwright/test';
import { parseExport } from '../../src/engine/verify';
import { expectAccessible, expectReady } from './privacy';

const family = parseExport(readFileSync(new URL('../../../data/export/reed-v-norman.json', import.meta.url), 'utf8'));
const asof = Object.keys(family.expected).sort().at(-1)!;
const owners = family.expected[asof];
const names = new Map(family.facts.people.map(({ id, name }) => [id, name]));

test('worksheet_shows_the_export_quote_and_its_scanned_text', async ({ page }) => {
  const death = family.deaths[0];
  const share = death.shares.find(({ heir }) => heir === 'jc-reed')!;
  const quote = family.quotes.find(({ era, id }) => era === death.era && id === share.quote_id)!;
  expect(quote.reading_text).not.toBe(quote.text);
  await page.goto('./#/worksheet');
  await expectReady(page);
  const step = page.locator('[data-worksheet-owner="jc-reed"] [data-worksheet-line]').first();
  await expect(step.getByRole('link', { name: quote.cite, exact: true })).toHaveAttribute('href', quote.url);
  const reading = step.locator('[data-quote-key]');
  await expect(reading).toHaveAttribute('cite', quote.url);
  expect(await reading.textContent()).toBe(quote.reading_text);
  const scanned = step.locator('[data-scanned-text]');
  await expect(scanned).toBeHidden();
  await step.getByText('Text as scanned', { exact: true }).click();
  await expect(scanned).toBeVisible();
  expect(await scanned.textContent()).toBe(quote.text);
});

test('print_css_has_every_owner_and_statute_line', async ({ page, browserName }, testInfo) => {
  await page.goto('./#/worksheet');
  await expectReady(page);
  const table = page.getByRole('table', { name: 'Owner shares' });
  await expect(table.locator('tbody tr')).toHaveCount(owners.length);
  for (const { owner, num, den, paths } of owners) {
    const row = table.getByRole('row').filter({ has: page.getByRole('rowheader', { name: names.get(owner), exact: true }) });
    const fraction = row.getByText(`${num}/${den}`, { exact: true });
    await expect(fraction).toBeVisible();
    await expect(fraction).toHaveCSS('white-space', 'nowrap');
    const details = page.locator(`[data-worksheet-owner="${owner}"]`);
    await expect(details.locator('[data-worksheet-line]')).toHaveCount(Number(paths));
    await expect(details.locator('blockquote').first()).toBeVisible();
  }
  const decimal = table.getByText('0.625', { exact: true });
  await expect(decimal).toBeVisible();
  await expect(decimal).toHaveCSS('white-space', 'nowrap');
  await expectAccessible(page, testInfo);
  await page.emulateMedia({ media: 'print' });
  await expect(page.getByRole('banner')).toBeHidden();
  await expect(page.getByRole('button', { name: 'Print worksheet' })).toBeHidden();
  if (browserName === 'chromium') {
    const file = testInfo.outputPath('worksheet.pdf');
    await page.pdf({ path: file, preferCSSPageSize: true });
    const normalize = (text: string) => text.replace(/-\s*\n\s*/g, '-').replace(/\s+/g, ' ').trim();
    const extracted = normalize(execFileSync('pdftotext', ['-layout', file, '-'], { encoding: 'utf8' }));
    for (const { owner } of owners) expect(extracted).toContain(names.get(owner)!);
    const statutes = await page.locator('[data-worksheet-owner] [data-quote-key]').allTextContents();
    expect(statutes.length).toBeGreaterThan(0);
    for (const line of new Set(statutes)) expect(extracted).toContain(normalize(line));
    expect(extracted).toContain(normalize('Georgia only. A worksheet to bring to a lawyer. Not legal advice.'));
    expect(execFileSync('pdfinfo', [file], { encoding: 'utf8' })).toMatch(/612 x 792 pts \(letter\)/);
  }
});

test('loading_strip_never_prints', async ({ page }) => {
  await page.goto('./#/worksheet');
  await expectReady(page);
  // The page's own strip stays a moment after the engine is ready, while it docks into the
  // header. Wait until the page removes it, put the same strip back so the check does not
  // depend on timing, then print: it must not cover the worksheet.
  const strip = page.locator('[data-honest-loader]');
  await expect(strip).toHaveCount(0);
  await page.evaluate(() => {
    const strip = document.createElement('div');
    strip.className = 'honest-loader';
    strip.setAttribute('data-honest-loader', '');
    strip.textContent = 'Engine 7.3 MB';
    document.getElementById('loader-root')!.append(strip);
  });
  await expect(strip).toBeVisible();
  await page.emulateMedia({ media: 'print' });
  await expect(strip).toBeHidden();
  await expect(page.locator('.worksheet [data-share-limit]')).toBeVisible();
});

test('says_not_legal_advice', async ({ page }) => {
  await page.goto('./#/worksheet');
  await expectReady(page);
  // The worksheet's own line says where the rules apply and what it is for (agreed with the phones).
  await expect(page.getByRole('main').getByText('Georgia only. A worksheet to bring to a lawyer. Not legal advice.', { exact: true })).toBeVisible();
});

test('worksheet_names_each_familys_verified_export_digest', async ({ page }) => {
  // Each court family's worksheet names the export file the page checked, not the whole store.
  for (const [id, route] of [['reed-v-norman', './#/worksheet'], ['frady-v-irvin', './#/worksheet?family=frady-v-irvin']]) {
    const bytes = readFileSync(new URL(`../../../data/export/${id}.json`, import.meta.url));
    const digest = createHash('sha256').update(bytes).digest('hex');
    await page.goto(route);
    await expectReady(page);
    const label = page.locator('[data-worksheet] .record-label');
    await expect(label).toContainText(`Export SHA-256 ${digest}`);
    await expect(label).not.toContainText('Source store');
  }
});

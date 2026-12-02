import { execFileSync } from 'node:child_process';
import { readFileSync } from 'node:fs';
import { expect, test } from '@playwright/test';
import { parseExport } from '../../src/engine/verify';
import { expectAccessible, expectReady } from './privacy';

const family = parseExport(readFileSync(new URL('../../../data/export/reed-v-norman.json', import.meta.url), 'utf8'));
const asof = Object.keys(family.expected).sort().at(-1)!;
const owners = family.expected[asof];
const names = new Map(family.facts.people.map(({ id, name }) => [id, name]));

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
    const statutes = await page.locator('[data-worksheet-owner] blockquote').allTextContents();
    for (const line of new Set(statutes)) expect(extracted).toContain(normalize(line));
    expect(execFileSync('pdfinfo', [file], { encoding: 'utf8' })).toMatch(/612 x 792 pts \(letter\)/);
  }
});

test('says_not_legal_advice', async ({ page }) => {
  await page.goto('./#/worksheet');
  await expectReady(page);
  await expect(page.getByRole('main').getByText('Information, not legal advice. Bring this worksheet to a lawyer.')).toBeVisible();
});

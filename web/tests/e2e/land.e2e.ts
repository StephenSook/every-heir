import { execFileSync } from 'node:child_process';
import { readFileSync } from 'node:fs';
import { expect, test } from '@playwright/test';
import { parseExport } from '../../src/engine/verify';
import { expectAccessible, expectReady } from './privacy';

const reed = parseExport(readFileSync(new URL('../../../data/export/reed-v-norman.json', import.meta.url), 'utf8'));
const dates = Object.keys(reed.expected).sort();
const first = Number(dates[0].slice(0, 4));
const last = Number(dates.at(-1)!.slice(0, 4));

test('slider_keys_step_and_jump', async ({ page }, testInfo) => {
  await page.goto('./');
  await expectReady(page);
  const slider = page.getByRole('slider', { name: 'Year' });
  await expect(slider).toHaveValue(String(last));
  await slider.focus();
  await slider.press('ArrowLeft');
  await expect(slider).toHaveValue(String(last - 1));
  await slider.press('PageDown');
  await expect(slider).toHaveValue(String(first));
  await slider.press('PageUp');
  await expect(slider).toHaveValue(String(last));
  await slider.press('Home');
  await expect(slider).toHaveValue(String(first - 1));
  await page.getByRole('button', { name: 'Next death' }).click();
  await expect(slider).toHaveValue(String(first));
  await page.getByRole('button', { name: 'Next death' }).click();
  await expect(slider).toHaveValue(String(last));
  await page.getByRole('button', { name: 'Previous death' }).click();
  await expect(slider).toHaveValue(String(first));
  await expectAccessible(page, testInfo);
});

test('asof_1898_1900_1921_match_cli', async ({ context, page }, testInfo) => {
  const snapshots = [first - 1, first + 1, last + 1].map((year) => `${year}-12-31`);
  // The CLI has no as-of flag. Ask the same native graph code it uses for these three dates.
  const code = `
from datetime import date
import json
from pathlib import Path
import sys
from everyheir.export import replay
from everyheir.families import build_graph, load_family
from everyheir.rules import load_rules

family = load_family(Path('families/reed-v-norman.json'))
graph = build_graph(family, load_rules())
try:
    replay(graph, family)
    tract = family['holdings'][0]['tract']
    snapshots = {}
    for stamp in sys.argv[1:]:
        result = graph.holdings(tract, date.fromisoformat(stamp))
        snapshots[stamp] = {
            'rows': [[row.owner, str(row.num), str(row.den), str(row.paths)] for row in result.owners],
            'unclear': result.unclear,
        }
    print(json.dumps(snapshots))
finally:
    graph.close()
`;
  const expected = JSON.parse(execFileSync('uv', ['run', '--frozen', 'python', '-I', '-c', code, ...snapshots], {
    cwd: new URL('../../../', import.meta.url), encoding: 'utf8',
  })) as Record<string, { rows: string[][]; unclear: string[] }>;
  const requests: string[] = [];
  context.on('request', (request) => requests.push(request.url()));
  await page.goto('./');
  await expectReady(page);
  const before = requests.length;
  const slider = page.getByRole('slider', { name: 'Year' });
  for (const date of snapshots) {
    const year = Number(date.slice(0, 4));
    const current = Number(await slider.inputValue());
    const forward = year > current;
    for (let i = 0; i < Math.abs(year - current); i++) await slider.press(forward ? 'ArrowRight' : 'ArrowLeft');
    const list = page.locator(`[data-holdings-asof="${date}"]`);
    await expect(list).toBeVisible();
    const actual = await list.locator('[data-owner]').evaluateAll((rows) => rows.map((row) => {
      const { owner, num, den, paths } = (row as HTMLElement).dataset;
      return [owner, num, den, paths];
    }));
    expect(actual.sort()).toEqual(expected[date].rows.sort());
    for (const row of expected[date].rows) {
      await expect(list.locator(`[data-owner="${row[0]}"]`)).toContainText(`${row[1]}/${row[2]}`);
    }
    if (expected[date].unclear.length) {
      await expect(page.locator('.asof-note')).toContainText(expected[date].unclear.join(', '));
    } else await expect(page.locator('.asof-note')).toHaveCount(0);
  }
  const share = page.locator('[data-owner="jc-reed"] button');
  await share.click();
  await expect(share).toHaveAttribute('aria-expanded', 'true');
  const citations = page.locator('[data-share-path]').getByRole('link', { name: /§ 2452\(4\)/ });
  await expect(citations).toHaveCount(2);
  for (const citation of await citations.all()) await expect(citation).toBeVisible();
  expect(requests.slice(before)).toEqual([]);
  await expectAccessible(page, testInfo);
});

test('signature_list_shows_its_limit_line', async ({ page, viewport }, testInfo) => {
  await page.goto('./');
  await expectReady(page);
  const slider = page.getByRole('slider', { name: 'Year' });
  await slider.press('Home');
  await expect(page.locator('[data-holdings-asof]')).toHaveAttribute('data-holdings-asof', `${first - 1}-12-31`);
  await page.getByText('Whose signature', { exact: true }).click();
  const signers = page.getByRole('table', { name: "Today's owners" });
  await expect(signers.locator('tbody tr')).toHaveCount(reed.expected[dates.at(-1)!].length);
  await expect(signers.getByRole('rowheader', { name: 'J. C. Reed' })).toBeVisible();
  await expect(signers.getByText('1/40', { exact: true }).first()).toHaveCSS('white-space', 'nowrap');
  await expect(signers.getByText('Status today unknown').first()).toBeVisible();
  await expect(page.getByText('Owners under the facts entered here. A lawyer confirms who must sign.')).toBeVisible();
  await expectAccessible(page, testInfo);
  if (viewport && viewport.width <= 899) {
    const sheet = page.getByRole('dialog', { name: 'Whose signature' });
    await expect(sheet).toBeVisible();
    await expect(sheet.getByRole('button', { name: 'Close signatures' })).toBeFocused();
    await page.keyboard.press('Escape');
    await expect(sheet).toBeHidden();
    await expect(page.getByRole('button', { name: 'Whose signature' })).toBeFocused();
  }
});

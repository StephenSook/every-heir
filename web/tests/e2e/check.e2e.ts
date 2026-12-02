import { execFileSync } from 'node:child_process';
import { readFileSync } from 'node:fs';
import { expect, test } from '@playwright/test';
import { expectAccessible, expectReady } from './privacy';

test('totals_equal_evidence_json', async ({ page }, testInfo) => {
  const cwd = new URL('../../../', import.meta.url);
  const generated = execFileSync('uv', ['run', '--frozen', 'python', '-I', 'web/scripts/court-evidence.py'], { cwd, encoding: 'utf8' });
  expect(readFileSync(new URL('web/src/evidence/court.json', cwd), 'utf8')).toBe(generated);
  const cli = execFileSync('uv', ['run', '--frozen', 'everyheir', 'check-opinions'], {
    cwd, encoding: 'utf8',
  });
  const lines = cli.trimEnd().split('\n');
  const sealed = lines.findIndex((line) => line.startsWith('Sealed blind result'));
  const rerun = lines.findIndex((line) => line.startsWith('Rerun with the current engine (not blind)'));
  const development = lines.findIndex((line) => line.startsWith('development set:'));
  expect(development).toBeGreaterThan(-1);
  expect(sealed).toBeGreaterThan(development);
  expect(rerun).toBeGreaterThan(sealed);

  await page.goto('./#/check');
  await expectReady(page);
  const main = page.getByRole('main');
  await expect(main.getByRole('heading', { level: 1 })).toHaveText('Court check');
  await expect(main.locator('[data-court-block]')).toHaveCount(3);
  for (const [index, block] of [lines.slice(sealed, rerun), lines.slice(rerun), lines.slice(development, sealed)].entries()) {
    const region = main.locator('[data-court-block]').nth(index);
    for (const line of block) await expect(region.getByText(line.trim(), { exact: true })).toBeVisible();
  }
  await expect(main.getByRole('table', { name: 'Model test' })).toContainText('Not run yet');
  await main.getByText('Compare court figures', { exact: true }).click();
  await expect(main.getByRole('table', { name: /Figures from Reed v\. Norman/ })).toBeVisible();
  await expectAccessible(page, testInfo);
});

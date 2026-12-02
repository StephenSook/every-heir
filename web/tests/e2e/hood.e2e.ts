import { readFileSync } from 'node:fs';
import { expect, test } from '@playwright/test';
import { expectAccessible, expectReady } from './privacy';

test('each_row_literal_is_in_claims_block', async ({ page }, testInfo) => {
  const readme = readFileSync(new URL('../../README.md', import.meta.url), 'utf8');
  const claims = readme.split('<!-- WEB-CLAIMS:START -->')[1]?.split('<!-- WEB-CLAIMS:END -->')[0] ?? '';
  const sources = [
    'web/src/engine/relate.worker.ts', 'web/src/engine/queries.ts', 'tests/test_ontology.py', 'README.md',
  ].map((file) => readFileSync(new URL(`../../../${file}`, import.meta.url), 'utf8'));
  expect(sources[0]).toContain("from '@relate/relate-wasm'");
  expect(sources[1]).toContain('cypher/*.cypher');
  expect(sources[2]).toContain('constraintsCreated"] == 96');
  expect(sources[3]).toContain('results/held-out-sealed.json');
  const labels = ['Embedded WASM', 'Shared cypher/ files', 'Ontology: 96 constraints', 'Sealed court check'];
  await page.goto('./');
  await expectReady(page);
  const hood = page.getByRole('region', { name: 'Under the hood' });
  await hood.getByText('Under the hood', { exact: true }).click();
  const rows = hood.locator('[data-hood-row]');
  await expect(rows).toHaveCount(labels.length);
  for (const [index, label] of labels.entries()) {
    expect(claims).toContain(label);
    const row = rows.nth(index);
    await expect(row.locator('summary')).toHaveText(label);
    await expect(row.locator('p')).toBeHidden();
    const detail = await row.locator('p').textContent();
    expect(detail?.trim()).toBeTruthy();
    expect(claims).toContain(detail!);
    await row.locator('summary').click();
    await expect(row.locator('p')).toBeVisible();
  }
  await expectAccessible(page, testInfo);

  await page.getByRole('button', { name: 'Menu', exact: true }).click();
  await page.getByRole('dialog', { name: 'Menu' }).getByRole('button', { name: 'Under the hood' }).click();
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Judge');
  await expect(hood.locator('[data-hood-row]').first()).toBeVisible();
});

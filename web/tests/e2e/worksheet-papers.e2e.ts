import { execFileSync } from 'node:child_process';
import { readFileSync } from 'node:fs';
import { expect, test } from '@playwright/test';
import { parseExport } from '../../src/engine/verify';
import { paperSources } from '../../src/ui/papers';
import { papersFromExport } from '../fixtures/papers-from-export';
import { expectAccessible, expectReady } from './privacy';

const family = parseExport(readFileSync(new URL('../../../data/export/reed-v-norman.json', import.meta.url), 'utf8'));
const names = new Map(family.facts.people.map(({ id, name }) => [id, name]));

// Each date's papers are the deaths and spouse shares on its owner paths, each naming the owners it
// holds up, worked out here from the export alone.
test('worksheet_lists_papers_to_gather_with_their_owners', async ({ page }, testInfo) => {
  for (const [index, asof] of Object.keys(family.expected).entries()) {
    const { deaths, marriages } = papersFromExport(family, asof);
    await page.goto(`./#/worksheet?asof=${asof}`);
    await expectReady(page);
    const section = page.locator('[data-worksheet] [data-worksheet-papers]');
    await expect(section.getByRole('heading', { name: 'Papers to gather' })).toBeVisible();
    await expect(section.getByText('Start with these. Not legal advice.', { exact: true })).toBeVisible();
    await expect(section.locator('[data-paper]')).toHaveCount(deaths.size + marriages.size);
    const expected = [
      ...[...deaths].map(([person, owners]) => [`death:${person}`, `Death certificate: ${names.get(person)}`, owners] as const),
      ...[...marriages].map(([pair, owners]) => [`marriage:${pair}`, 'Marriage record: ', owners] as const),
    ];
    for (const [key, title, owners] of expected) {
      // A marriage key in the page lists the decedent first; the export's is sorted.
      const item = key.startsWith('marriage:')
        ? section.locator('[data-paper^="marriage:"]').filter({ hasText: names.get(key.slice(9).split('+')[0])! })
        : section.locator(`[data-paper="${key}"]`);
      await expect(item, `${key} on ${asof}`).toHaveCount(1);
      await expect(item.getByText(title)).toBeVisible();
      const listed = (await item.locator('[data-paper-owners]').innerText()).replace(/^Holds up /, '').split(' · ');
      expect(new Set(listed), `${key} on ${asof}`).toEqual(new Set([...owners].map((owner) => names.get(owner))));
    }
    await expect(section.getByRole('link', { name: 'the probate court in the county where the person lived' }))
      .toHaveAttribute('href', paperSources.probate.url);
    // The quotes behind each office sit under one Sources, closed when the page opens. A later
    // date opened in the same page keeps it as it was.
    const sources = section.locator('details.worksheet-sources');
    const open = await sources.evaluate((details) => (details as HTMLDetailsElement).open);
    if (index === 0) expect(open).toBe(false);
    if (!open) await sources.locator('summary').click();
    await expect(sources).toHaveAttribute('open', '');
    for (const item of await sources.locator('[data-paper-source]').all()) {
      const key = (await item.getAttribute('data-paper-source')) as keyof typeof paperSources;
      await expect(item).toContainText(`"${paperSources[key].quote}"`);
      await expect(item.getByRole('link', { name: paperSources[key].publisher })).toHaveAttribute('href', paperSources[key].url);
    }
    await expectAccessible(page, testInfo);
  }
});

test('the printed worksheet keeps the papers and where to get them', async ({ page, browserName }, testInfo) => {
  test.skip(browserName !== 'chromium', 'Only Chromium prints to PDF.');
  const asof = Object.keys(family.expected).sort().at(-1)!;
  await page.goto(`./#/worksheet?asof=${asof}`);
  await expectReady(page);
  const titles = await page.locator('[data-paper] strong').allTextContents();
  expect(titles.length).toBeGreaterThan(0);
  await page.emulateMedia({ media: 'print' });
  const file = testInfo.outputPath('worksheet-papers.pdf');
  await page.pdf({ path: file, preferCSSPageSize: true });
  const extracted = execFileSync('pdftotext', ['-layout', file, '-'], { encoding: 'utf8' }).replace(/\s+/g, ' ');
  expect(extracted).toContain('Papers to gather');
  expect(extracted).toContain('Start with these. Not legal advice.');
  for (const title of titles) expect(extracted).toContain(title);
  // Printed links carry their address.
  expect(extracted).toContain(paperSources.state.url);
});

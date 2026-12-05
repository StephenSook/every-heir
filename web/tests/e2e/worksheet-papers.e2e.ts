import { execFileSync } from 'node:child_process';
import { readFileSync } from 'node:fs';
import { expect, test } from '@playwright/test';
import { parseExport } from '../../src/engine/verify';
import { paperSources, STATE_RECORDS_FROM, type PaperSource } from '../../src/ui/papers';
import { heirStatementSource } from '../../src/ui/heir-statements';
import { papersFromExport } from '../fixtures/papers-from-export';
import { expectAccessible, expectReady } from './privacy';

const family = parseExport(readFileSync(new URL('../../../data/export/reed-v-norman.json', import.meta.url), 'utf8'));
const names = new Map(family.facts.people.map(({ id, name }) => [id, name]));

// Each date's papers are the deaths and spouse shares on its owner paths, each naming the owners
// whose paths use it, worked out here from the export alone.
test('worksheet_lists_papers_to_gather_with_their_owners', async ({ page }, testInfo) => {
  for (const [index, asof] of Object.keys(family.expected).entries()) {
    const { deaths, marriages, people } = papersFromExport(family, asof);
    // The sources these papers rest on: the Georgia-only and probate lines always, a death's by its
    // range against 1919, and the marriage pair for any marriage.
    const cited = new Set<PaperSource>(['georgia', 'probate', 'probateElsewhere']);
    for (const person of deaths.keys()) {
      const { died_from, died_to } = people.get(person)!;
      if (died_to! >= STATE_RECORDS_FROM) cited.add('state').add('county');
      if (died_from! < STATE_RECORDS_FROM) cited.add('older').add('statewide');
    }
    if (marriages.size) cited.add('marriageCounty').add('marriageState');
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
      const [a, b] = key.slice('marriage:'.length).split('+');
      const item = key.startsWith('marriage:')
        ? section.locator(`[data-paper="marriage:${a}+${b}"], [data-paper="marriage:${b}+${a}"]`)
        : section.locator(`[data-paper="${key}"]`);
      await expect(item, `${key} on ${asof}`).toHaveCount(1);
      await expect(item.getByText(title)).toBeVisible();
      const listed = (await item.locator('[data-paper-owners]').innerText()).replace(/^On the paths of /, '').split(' · ');
      expect(new Set(listed), `${key} on ${asof}`).toEqual(new Set([...owners].map((owner) => names.get(owner))));
    }
    await expect(section.getByText("The offices named are Georgia's, for deaths and marriages in Georgia.", { exact: true })).toBeVisible();
    await expect(section.getByRole('link', { name: 'the probate court in the county where the person lived' }))
      .toHaveAttribute('href', paperSources.probate.url);
    await expect(section.getByRole('link', { name: 'the county where the land is' }))
      .toHaveAttribute('href', paperSources.probateElsewhere.url);
    // The quotes behind each office sit under one Sources, closed when the page opens. A later
    // date opened in the same page keeps it as it was.
    const sources = section.locator('details.worksheet-sources');
    const open = await sources.evaluate((details) => (details as HTMLDetailsElement).open);
    if (index === 0) expect(open).toBe(false);
    if (!open) await sources.locator('summary').click();
    await expect(sources).toHaveAttribute('open', '');
    await expect(sources.locator('[data-paper-source]')).toHaveCount(cited.size);
    for (const item of await sources.locator('[data-paper-source]').all()) {
      const key = (await item.getAttribute('data-paper-source')) as PaperSource;
      expect(cited.has(key), `${key} on ${asof}`).toBe(true);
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
  // Printed links carry their address, and the source quotes print with Sources closed.
  expect(extracted).toContain(paperSources.state.url);
  await expect(page.locator('[data-worksheet-papers] details.worksheet-sources')).not.toHaveAttribute('open', '');
  for (const key of ['state', 'older', 'probate'] as const) expect(extracted).toContain(paperSources[key].quote);
  // The no-other-heirs lines' Source prints closed too.
  await expect(page.locator('[data-worksheet-heirs] details.worksheet-sources')).not.toHaveAttribute('open', '');
  for (const quote of heirStatementSource.quotes) expect(extracted).toContain(quote);
});

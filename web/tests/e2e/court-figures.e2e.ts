import { readdirSync, readFileSync } from 'node:fs';
import { expect, test } from '@playwright/test';
import type { Figure } from '../../src/ui/court-families';
import { fillOwnFamily } from './own-family-fixture';
import { expectAccessibleFromTop, expectReady } from './privacy';

const { cases } = JSON.parse(readFileSync(new URL('../../src/evidence/court.json', import.meta.url), 'utf8')) as {
  cases: { cite: string; url: string; figures: Figure[] }[];
};
const exportsDir = new URL('../../../data/export/', import.meta.url);
const familyIds = new Map(readdirSync(exportsDir).filter((file) => file.endsWith('.json')).map((file) => {
  const { title } = JSON.parse(readFileSync(new URL(file, exportsDir), 'utf8')) as { title?: string };
  return [title?.replace(/ \([^()]*\)$/, ''), file.slice(0, -'.json'.length)] as const;
}));
const families = cases.map((courtCase) => ({ ...courtCase, id: familyIds.get(courtCase.cite.replace(/, \d.*$/, ''))! }));
const reed = families.find(({ id }) => id === 'reed-v-norman')!;

function lineFromEvidence(figure: Figure) {
  const kinds: Record<Figure['label'], string> = {
    "the court's own figure": 'Court',
    'claimed by the heirs and upheld': 'Court',
    'stated in the facts, not decided': 'Stated in the opinion',
    'claimed, not decided': 'Claimed',
    'left open by the court': '',
  };
  if (figure.ambiguous) return `Stated in the opinion: ${figure.court}`;
  const results = { matched: 'matched', mismatched: `graph ${figure.graph}`, refused: 'not worked out', left_open: '' };
  return `${kinds[figure.label]}: ${figure.court}, ${results[figure.verdict]}`;
}

type Person = { died_from: string | null; died_to: string | null };
const people = (id: string) => (JSON.parse(readFileSync(new URL(`${id}.json`, exportsDir), 'utf8')) as
  { facts: { people: Person[] } }).facts.people;
// The figures for one owner each whose opinion date and the land's date have no death between them,
// worked out here from the export, not from the page's own code.
function shownAt(family: (typeof families)[number], asof: string) {
  return family.figures.filter(({ as_of, owner_ids, label }) => {
    if (!as_of || owner_ids.length !== 1 || label === 'left open by the court') return false;
    const [from, to] = as_of < asof ? [as_of, asof] : [asof, as_of];
    return !people(family.id).some(({ died_from, died_to }) => died_from && died_to && died_to > from && died_from <= to);
  });
}

test("Reed shows each owner's own court figure on the land's last date, and none before it", async ({ page }, testInfo) => {
  await page.goto('./#/');
  await expectReady(page);
  const owners = page.locator('.land-owners');
  const asof = (await owners.getAttribute('data-holdings-asof'))!;
  const expected = shownAt(reed, asof);
  // Every one of Reed's owners at the end has a figure of their own (J. C. Reed's 5/8 among them).
  expect(expected.length).toBe(8);
  for (const figure of expected) {
    const row = owners.locator(`li[data-owner="${figure.owner_ids[0]}"]`);
    await expect(row.locator('> .land-court-figure p')).toHaveText([lineFromEvidence(figure)]);
  }
  await expect(owners.locator('.land-court-figure')).toHaveCount(expected.length);
  await expect(owners.locator('li[data-owner="jc-reed"] .land-court-figure p')).toHaveText('Court: 5/8, matched');

  const row = owners.locator('li[data-owner="jc-reed"]');
  const button = row.getByRole('button');
  const quote = row.locator('details').first();
  await expect(quote.locator('blockquote')).toBeHidden();
  const summary = quote.locator('summary');
  await summary.focus();
  await summary.press('Enter');
  const jcReed = expected.find(({ owner_ids }) => owner_ids[0] === 'jc-reed')!;
  await expect(quote.locator('blockquote')).toHaveText(jcReed.quote);
  await expect(quote.getByRole('link', { name: 'Read opinion' }))
    .toHaveAttribute('href', reed.url.replace('/cases/', '/html/').replace(/\.json$/, '.html'));
  await expect(button).toHaveAttribute('aria-expanded', 'false');
  await expectAccessibleFromTop(page, testInfo);
  await button.click();
  await expect(button).toHaveAttribute('aria-expanded', 'true');
  await expect(page.locator('[data-share-path]')).toBeVisible();

  // On an earlier date a death lies between it and the opinion, so no figure shows. Opened by its
  // address: on a phone the open path covers the date buttons.
  const earlier = Object.keys((JSON.parse(readFileSync(new URL(`${reed.id}.json`, exportsDir), 'utf8')) as
    { expected: Record<string, unknown> }).expected)[0];
  expect(shownAt(reed, earlier)).toEqual([]);
  await page.goto(`./#/?asof=${earlier}`);
  await expect(owners).toHaveAttribute('data-holdings-asof', earlier);
  await expect(owners.locator('.land-court-figure')).toHaveCount(0);
});

for (const family of families.filter(({ id }) => id !== reed.id)) {
  if (!family.figures.some(({ verdict, owner_ids }) => verdict === 'matched' && owner_ids.length === 1)) continue;
  test(`${family.id} shows its matched court figure on the land`, async ({ page }) => {
    await page.goto(`./#/?family=${family.id}`);
    await expectReady(page);
    const owners = page.locator('.land-owners');
    const asof = (await owners.getAttribute('data-holdings-asof'))!;
    const expected = shownAt(family, asof);
    expect(expected.some(({ verdict }) => verdict === 'matched')).toBe(true);
    for (const figure of expected) {
      await expect(owners.locator(`li[data-owner="${figure.owner_ids[0]}"] > .land-court-figure p`))
        .toHaveText([lineFromEvidence(figure)]);
    }
    await expect(owners.locator('.land-court-figure')).toHaveCount(expected.length);
  });
}

// Roach's 1/6 is the share Joseph S. Roach III deeded away in December 1993 (the record marks the
// figure AMBIGUOUS), so on the land it is stated, not matched, though the fractions agree.
test("Roach's deeded-away sixth is stated, not matched", async ({ page }) => {
  await page.goto('./#/?family=roach-v-roach');
  await expectReady(page);
  const roach = families.find(({ id }) => id === 'roach-v-roach')!;
  expect(roach.figures.filter(({ ambiguous }) => ambiguous).map(({ owner_ids }) => owner_ids)).toEqual([['roach-child-1']]);
  const line = page.locator('.land-owners li[data-owner="roach-child-1"] .land-court-figure p');
  await expect(line).toHaveText('Stated in the opinion: 1/6');
  await expect(page.locator('.land-owners .land-court-figure', { hasText: 'matched' })).toHaveCount(0);
});

test('a family entered on the page has owner rows without court figures', async ({ page }) => {
  await page.goto('./#/');
  await expectReady(page);
  await expect(page.locator('.land-court-figure').first()).toBeVisible();
  const { eligibility } = await fillOwnFamily(page);
  await eligibility.selectOption('yes');
  await page.getByRole('button', { name: 'Work out shares' }).click();
  const owners = page.getByRole('list', { name: /^Owners of the tract on / });
  await expect(owners.locator('strong')).toHaveText(['1/2', '1/2']);
  await expect(owners.locator('.land-court-figure')).toHaveCount(0);
});

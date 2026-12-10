import { readFileSync } from 'node:fs';
import { expect, test, type Page, type TestInfo } from '@playwright/test';
import { parseExport } from '../../src/engine/verify';
import { landRows } from './edit-fixture';
import { expectAccessibleFromTop, expectReady } from './privacy';

type Branch = { answer: string; expect: { deaths: { person: string; shares: { heir: string; num: string; den: string }[] }[] } };
const vectors = (JSON.parse(readFileSync(new URL('../../../vectors/both-ways.json', import.meta.url), 'utf8')) as {
  vectors: { id: string; death: string; branches: Branch[] }[];
}).vectors;
const family = (id: string) => parseExport(readFileSync(new URL(`../../../data/export/${id}.json`, import.meta.url), 'utf8'));

// The engine's shares for the stopped death on each answer, as Python's both_ways.py gives them.
function shares(id: string, death: string) {
  const { branches } = vectors.find((vector) => vector.id === `${id}/${death}`)!;
  return branches.map(({ answer, expect: wanted }) => ({ answer,
    shares: wanted.deaths.find(({ person }) => person === death)!.shares }));
}

// Each case's section title, and its plain line that the record decides neither answer and what would.
const cases = [
  { id: 'brittain-bros-v-davis', death: 'jw-davis', title: 'Both answers', headings: ["If the widow of J. W. Davis took a child's part",
    'If the widow of J. W. Davis took dower'],
  undecided: "The record does not show whether the widow of J. W. Davis took a child's part or dower, so it decides "
    + 'neither answer. A record of that election, if there is one, would settle it.' },
  // Who died first: the record gives the other adult child no date, so the card shows each order of death.
  { id: 'payton-v-johnson', death: 'james-payton-sr', title: 'Both orders of death', headings: ['If James Payton, Sr. died first',
    'If the other adult child of James Payton, Sr., by a previous marriage died first'],
  undecided: 'No date in the record shows whether the other adult child of James Payton, Sr., by a previous marriage '
    + 'outlived James Payton, Sr., so the record decides neither order. A court could decide it, or a paper that shows '
    + "who outlived whom, such as the date one of them died or a day one was alive after the other's death." },
] as const;

// One check for each case's stop card. Each case's test is written out by name below, so the claims
// ledger can name the Brittain one.
async function stopCardShowsBothAnswers(page: Page, testInfo: TestInfo,
  { id, death, title, headings, undecided }: (typeof cases)[number]) {
    const { facts } = family(id);
    const names = new Map(facts.people.map((person) => [person.id, person.name]));
    await page.goto(`./#/?family=${id}`);
    await expectReady(page);
    const card = page.locator(`[data-stopped-death="${death}"]`);
    const both = card.locator(`[data-both-ways="${death}"]`);
    await expect(both.getByRole('heading', { level: 2 })).toHaveText(title);
    const said = both.locator('[data-both-ways-undecided]');
    await expect(said).toBeVisible();
    await expect(said).toHaveText(undecided);
    await expect(both).toContainText('These are what-ifs, not the record.');
    const branches = both.locator('.both-ways-branch');
    await expect(branches).toHaveCount(2);
    for (const [index, { answer, shares: wanted }] of shares(id, death).entries()) {
      const branch = branches.nth(index);
      await expect(branch).toHaveAttribute('data-both-ways-answer', answer);
      await expect(branch.getByRole('heading', { level: 3 })).toHaveText(headings[index]);
      const rows = branch.locator('[data-both-ways-heir]');
      await expect(rows).toHaveCount(wanted.length);
      for (const [at, { heir, num, den }] of wanted.entries()) {
        const row = rows.nth(at);
        await expect(row).toHaveAttribute('data-both-ways-heir', heir);
        await expect(row).toContainText(`${names.get(heir)} ${num}/${den}`);
        // Every share keeps its statute line, a link to its source.
        await expect(row.getByRole('link')).toHaveText(/^Code of \d{4} § \S+$/);
      }
    }
    // Side by side on a wide screen, one above the other on a phone.
    const [first, second] = [(await branches.nth(0).boundingBox())!, (await branches.nth(1).boundingBox())!];
    if (page.viewportSize()!.width >= 900) expect(Math.abs(first.y - second.y)).toBeLessThan(2);
    else expect(second.y).toBeGreaterThanOrEqual(first.y + first.height);
    // The record is unchanged: the land still says the split is not worked out.
    await expect(page.locator('.land-strip-stopped')).toContainText('The split is not worked out.');
    for (const width of [320, 390]) {
      await page.setViewportSize({ width, height: 844 });
      await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth), { message: `${width}px` }).toBe(width);
    }
    await expectAccessibleFromTop(page, testInfo);
}

test("brittain-bros-v-davis's stop card shows both answers side by side, each with its owners and statute lines",
  async ({ page }, testInfo) => stopCardShowsBothAnswers(page, testInfo, cases[0]));

test("payton-v-johnson's stop card shows both answers side by side, each with its owners and statute lines",
  async ({ page }, testInfo) => stopCardShowsBothAnswers(page, testInfo, cases[1]));

test("dower names the widow's life interest, and an answer about who died first doesn't restate it", async ({ page }) => {
  await page.goto('./#/?family=brittain-bros-v-davis');
  await expectReady(page);
  const dower = page.locator('[data-both-ways-answer="dower"]');
  await expect(dower.locator('[data-both-ways-left-out]')).toHaveText(
    'The widow of J. W. Davis took dower, a life interest, in place of a share of the land.');
  await expect(page.locator('[data-both-ways-answer="child_part"] [data-both-ways-left-out]')).toHaveCount(0);
  await page.goto('about:blank');
  await page.goto('./#/?family=payton-v-johnson');
  await expectReady(page);
  await expect(page.locator('[data-both-ways-answer="died_first"] [data-both-ways-heir]')).toHaveCount(2);
  await expect(page.locator('[data-both-ways-left-out]')).toHaveCount(0);
});

// An answer is the same edit the card's Add election makes: once the record says dower, the land holds
// exactly the owners the dower answer gave, and the answers go with the card.
test('adding the answer gives the land the owners that answer showed', async ({ page }) => {
  await page.goto('./#/?family=brittain-bros-v-davis');
  await expectReady(page);
  const dower = page.locator('[data-both-ways-answer="dower"] [data-both-ways-heir]');
  await expect(dower).toHaveCount(6);
  const shown = (await dower.evaluateAll((items) => items.map((item) => `${(item as HTMLElement).dataset.bothWaysHeir} `
    + item.querySelector('strong')!.textContent))).sort();
  const card = page.locator('[data-stopped-death="jw-davis"]');
  await card.getByRole('combobox', { name: 'Election' }).selectOption({ label: 'Dower' });
  await card.getByRole('button', { name: 'Add election' }).click();
  await expect(card).toHaveCount(0);
  await expect(page.locator('[data-both-ways]')).toHaveCount(0);
  await expect.poll(() => landRows(page).locator('[data-owner]').evaluateAll((items) => items.map((item) => {
    const { owner, num, den } = (item as HTMLElement).dataset;
    return `${owner} ${num}/${den}`;
  }).sort())).toEqual(shown);
});

// Several people's survival, or a husband under a widow-only rule, is more than one question: the card
// shows its reasons and fix only.
test('a death stopped on more than one question shows no answers', async ({ page }) => {
  for (const [id, death] of [['bell-v-carter', 'mary-a-carter'], ['hughes-v-heard', 'tiskie-lindsey'],
    ['jones-v-alexander', 'nunnally-daughter']] as const) {
    await page.goto('about:blank');
    await page.goto(`./#/?family=${id}`);
    await expectReady(page);
    const card = page.locator(`[data-stopped-death="${death}"]`);
    await expect(card, id).toBeVisible();
    // The card's reasons are there. The page asks the worker only for a death stopped for one reason.
    await expect(card.locator('.land-stop-reason').first(), id).toBeVisible();
    await expect(page.locator('[data-both-ways]'), id).toHaveCount(0);
  }
});

// Reed v. Norman settles every death: no stop card, so the first screen has no answers to show.
test('Reed has no stop card and no answers', async ({ page }) => {
  await page.goto('./');
  await expectReady(page);
  await expect(page.locator('[data-stopped-death]')).toHaveCount(0);
  await expect(page.locator('[data-both-ways]')).toHaveCount(0);
});

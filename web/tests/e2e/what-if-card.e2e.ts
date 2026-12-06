import { readFileSync } from 'node:fs';
import { expect, test } from '@playwright/test';
import { parseExport } from '../../src/engine/verify';
import { cardCanAnswer } from '../../src/ui/card-what-if';
import { expectAccessible, expectReady, READY_TIMEOUT } from './privacy';

// A what-if replays the family on a copy in the tab's own engine, which takes a few seconds on a
// busy runner, so the first look for an answer waits as long as the engine's own check.
const answered = { timeout: READY_TIMEOUT };

const reed = parseExport(readFileSync(new URL('../../../data/export/reed-v-norman.json', import.meta.url), 'utf8'));
const names = new Map(reed.facts.people.map(({ id, name }) => [id, name]));
// The cards that ask: each settled death that is over by the date, whose what-if can answer.
const settled = new Set(reed.deaths.filter((death) => death.settled).map(({ person }) => person));
const asking = (asof: string) => reed.facts.people
  .filter((person) => settled.has(person.id) && !!person.died_to && person.died_to <= asof
    && cardCanAnswer(person, reed.facts.people, settled))
  .map(({ id }) => id).sort();

test('a death card asks what if that person had not died, and answers under the bar on a copy', async ({ page }, testInfo) => {
  await page.goto('./#/?asof=1920-12-31');
  await expectReady(page);
  const headline = await page.getByRole('heading', { level: 1 }).textContent();
  const owners = await page.locator('.land-owners [data-owner]').evaluateAll((rows) => rows.map((row) => row.textContent));
  const family = page.getByRole('region', { name: 'Family' });
  const buttons = family.locator('[data-what-if]');
  expect(await buttons.evaluateAll((list) => list.map((button) => button.getAttribute('data-what-if')).sort()))
    .toEqual(asking('1920-12-31'));
  expect(asking('1920-12-31').length).toBeGreaterThan(0);

  const rachel = family.getByRole('button', { name: "What if Rachel Norman Reed hadn't died?", exact: true });
  await expect(rachel).toHaveText('What if?');
  await expect(rachel).toHaveAttribute('aria-pressed', 'false');
  await rachel.click();
  const card = page.locator('.what-if-card');
  const result = card.getByRole('region', { name: 'What-if result' });
  await expect(result.getByRole('heading', { level: 2 })).toHaveText(`If ${names.get('rachel-norman-reed')} had no recorded death`, answered);
  // The same answer the what-if form gives: her eight heirs' shares go, and her half stays with her.
  await expect(result.getByRole('status')).toHaveText('9 owners change on December 31, 1920.');
  await expect(result.locator('[data-what-if-owner="jb-norman"] td')).toHaveText(['1/8', 'No share']);
  await expect(result.getByText("Tried on a copy. The family's land is unchanged.", { exact: true })).toBeVisible();
  // The answer opens above the cards, so its heading takes focus.
  await expect(result.getByRole('heading', { level: 2 })).toBeFocused();
  await expect(result.getByRole('heading', { level: 2 })).toBeInViewport();
  // Before and after as two bars, each owner in one pattern in both and beside its table row, and
  // each piece as wide as its share: J. C. Reed 5/8 before, 1/2 in the what-if.
  const strips = card.locator('.what-if-strip');
  await expect(strips).toHaveCount(2);
  await expect(strips.nth(0).locator('[data-segment="owner"]')).toHaveCount(reed.expected['1920-12-31'].length);
  const swatch = await card.locator('[data-what-if-owner="jc-reed"] .land-swatch').getAttribute('data-pattern');
  expect(swatch).toBeTruthy();
  for (const [index, share] of [[0, 5 / 8], [1, 1 / 2]] as const) {
    const piece = strips.nth(index).locator('[data-strip-owner="jc-reed"]');
    await expect(piece).toHaveAttribute('data-pattern', swatch!);
    const [whole, part] = await Promise.all([strips.nth(index).boundingBox(), piece.boundingBox()]);
    expect(part!.width / whole!.width).toBeCloseTo(share, 1);
  }
  await expect(rachel).toHaveAttribute('aria-pressed', 'true');
  // The land itself is unchanged.
  await expect(page.getByRole('heading', { level: 1 })).toHaveText(headline!);
  expect(await page.locator('.land-owners [data-owner]').evaluateAll((rows) => rows.map((row) => row.textContent))).toEqual(owners);
  await page.evaluate(() => window.scrollTo(0, 0));
  await expectAccessible(page, testInfo);

  // Hide closes it and puts focus back on the card's button.
  await result.getByRole('button', { name: 'Hide what-if result' }).click();
  await expect(card).toHaveCount(0);
  await expect(rachel).toBeFocused();
  await expect(rachel).toHaveAttribute('aria-pressed', 'false');
});

test('pressing the card again closes it, and another date clears it', async ({ page }) => {
  await page.goto('./#/?asof=1920-12-31');
  await expectReady(page);
  const family = page.getByRole('region', { name: 'Family' });
  const rachel = family.getByRole('button', { name: "What if Rachel Norman Reed hadn't died?", exact: true });
  const card = page.locator('.what-if-card');
  const heading = card.getByRole('heading', { level: 2 });
  await rachel.click();
  await expect(heading).toHaveText('If Rachel Norman Reed had no recorded death', answered);
  await rachel.click();
  await expect(card).toHaveCount(0);
  await rachel.click();
  await expect(heading).toBeVisible(answered);
  // Another date clears it for good: coming back does not bring it back.
  await page.getByRole('button', { name: 'Previous death' }).click();
  await expect(card).toHaveCount(0);
  // At the end of 1899 only J. J. Reed's death is over, and his card has no What if? (see below).
  await expect(family.locator('[data-what-if]')).toHaveCount(asking('1899-12-31').length);
  await page.getByRole('button', { name: 'Next death' }).click();
  await expect(page.getByRole('slider', { name: 'Year' })).toHaveValue('1920');
  await expect(card).toHaveCount(0);
  await rachel.click();
  await expect(heading).toHaveText('If Rachel Norman Reed had no recorded death', answered);
  // Leaving the land clears it too.
  await page.evaluate(() => { location.hash = '#/check'; });
  await expect(page.getByRole('heading', { level: 1 })).toHaveText(/court check/i);
  await page.evaluate(() => { location.hash = '#/?asof=1920-12-31'; });
  await expect(rachel).toBeVisible();
  await expect(card).toHaveCount(0);
});

// A card asks what if only where the answer can come back. J. J. Reed's what-if takes his death away,
// and the record has no day he was alive after Rachel Norman Reed's 1920 death, so it could only stop:
// his card has none (the what-if form still asks it). Every card that answers keeps its button, and
// each one answers.
test('a card asks what if only where the answer can come back', async ({ page }) => {
  const asks: Record<string, string[]> = {
    'reed-v-norman': ['rachel-norman-reed'], 'jones-v-alexander': ['mollie-nunnally'], 'roach-v-roach': ['roach-decedent'],
    'frady-v-irvin': ['frady-decedent'], 'gigger-v-white': ['gigger-decedent'],
    'bell-v-carter': [], 'brittain-bros-v-davis': [], 'hughes-v-heard': [], 'payton-v-johnson': [],
  };
  expect(asking('1920-12-31')).toEqual(asks['reed-v-norman']);
  for (const [id, people] of Object.entries(asks)) {
    await page.goto('about:blank');
    await page.goto(`./#/?family=${id}`);
    await expectReady(page);
    await expect(page.getByRole('heading', { level: 1 })).not.toHaveText('');
    const buttons = page.locator('[data-what-if]');
    await expect.poll(() => buttons.evaluateAll((list) => list.map((button) => button.getAttribute('data-what-if')).sort()), { message: id })
      .toEqual(people);
    for (const person of people) {
      await page.locator(`[data-what-if="${person}"]`).click();
      const card = page.locator('.what-if-card');
      await expect(card.getByRole('region', { name: 'What-if result' }).getByRole('status'), id).toBeVisible(answered);
      await expect(card.getByText('What if stopped'), id).toHaveCount(0);
      await card.getByRole('button', { name: 'Hide what-if result' }).click();
      await expect(card).toHaveCount(0);
    }
  }
  await page.goto('about:blank');
  await page.goto('./#/?asof=1920-12-31');
  await expectReady(page);
  await expect(page.locator('[data-what-if="rachel-norman-reed"]')).toHaveCount(1);
  await expect(page.locator('[data-what-if="jj-reed"]')).toHaveCount(0);
});

test('a date chosen while a card what-if is on its way drops the answer', async ({ page }) => {
  await page.goto('./#/?asof=1920-12-31');
  await expectReady(page);
  const family = page.getByRole('region', { name: 'Family' });
  await family.getByRole('button', { name: "What if Rachel Norman Reed hadn't died?", exact: true }).click();
  const previous = page.getByRole('button', { name: 'Previous death' });
  await previous.click();
  // The date's read waits behind the what-if in the engine's queue.
  await expect(page.getByRole('slider', { name: 'Year' })).toHaveValue('1899', answered);
  await expectReady(page);
  await expect(page.locator('.what-if-card')).toHaveCount(0);
  await expect(page.locator('.what-if-card h2')).toHaveCount(0);
  expect(await page.evaluate(() => document.activeElement?.closest('.what-if-card') ?? null)).toBeNull();
});

// An answer that arrives late must never move the date controls out from under a click: once they
// are on screen, the answer opens below them and the page does not scroll.
test('the answer opens under the date controls and never moves them', async ({ page }) => {
  await page.goto('./#/?asof=1920-12-31');
  await expectReady(page);
  const previous = page.getByRole('button', { name: 'Previous death' });
  const next = page.getByRole('button', { name: 'Next death' });
  const slider = page.getByRole('slider', { name: 'Year' });
  const boxes = () => Promise.all([previous, next, slider].map((control) => control.boundingBox()));
  await page.getByRole('region', { name: 'Family' })
    .getByRole('button', { name: "What if Rachel Norman Reed hadn't died?", exact: true }).click();
  // Where a person reaching for the date would see the controls, while the answer may still be on
  // its way: whichever comes first, nothing may move after this.
  await previous.scrollIntoViewIfNeeded();
  const before = await boxes();
  const result = page.locator('.what-if-card').getByRole('region', { name: 'What-if result' });
  await expect(result.getByRole('status')).toHaveText('9 owners change on December 31, 1920.', answered);
  expect(await page.locator('.what-if-card').evaluate((card) =>
    !!(document.querySelector('.date-slider')!.compareDocumentPosition(card) & Node.DOCUMENT_POSITION_FOLLOWING))).toBe(true);
  const after = await boxes();
  for (const [index, box] of after.entries()) {
    expect(Math.abs(box!.y - before[index]!.y)).toBeLessThanOrEqual(0.5);
    expect(Math.abs(box!.x - before[index]!.x)).toBeLessThanOrEqual(0.5);
  }
});

test('a family with no worked-out death has no what-if on its cards', async ({ page }) => {
  await page.goto('./#/?family=bell-v-carter');
  await expectReady(page);
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Shares are not worked out.');
  await expect(page.locator('[data-what-if]')).toHaveCount(0);
});

// A family line runs through the gap below Rachel Norman Reed's card, right where her What if? sits.
// The button stays clear, so a line that bends or splits under a What if? (Jones, Roach) still shows,
// and a paper halo around its letters keeps the words readable where the line crosses them.
test("a family line passes a card's What if? without striking out its words", async ({ page, viewport }) => {
  test.skip(!viewport || viewport.width < 900, 'The chart is the desktop layout; a phone lists the family');
  await page.goto('./#/?asof=1920-12-31');
  await expectReady(page);
  const button = page.locator('.family-chart [data-what-if="rachel-norman-reed"]');
  await expect(button).toBeVisible();
  const { background, shadow, paper } = await button.evaluate((element) => ({
    background: getComputedStyle(element).backgroundColor,
    shadow: getComputedStyle(element).textShadow,
    paper: getComputedStyle(document.body).backgroundColor,
  }));
  expect(background).toBe('rgba(0, 0, 0, 0)');
  // Four paper-coloured halos around the letters.
  expect(shadow.split(paper).length - 1).toBe(4);
});

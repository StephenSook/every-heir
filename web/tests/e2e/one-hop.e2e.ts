import { readFileSync } from 'node:fs';
import { expect, test, type Page } from '@playwright/test';
import { expectAccessible, expectReady } from './privacy';
import { expectFoldedCode } from './refusal-codes';

const holdings = readFileSync(new URL('../../../cypher/holdings.cypher', import.meta.url), 'utf8');
const every = '-[:PASSED_TO]->{0,30}';
const reed = JSON.parse(readFileSync(new URL('../../../data/export/reed-v-norman.json', import.meta.url), 'utf8')) as {
  expected: Record<string, { owner: string }[]>;
  facts: { people: { id: string; name: string }[] };
};
// The one-level reading the page must show, from facts/FACTS.json (keyed by dotted names) and the
// Reed export's own owners after the 1920 death, so the page and FACTS cannot drift apart.
const { facts } = JSON.parse(readFileSync(new URL('../../../facts/FACTS.json', import.meta.url), 'utf8')) as {
  facts: Record<string, { value: string | number }>;
};
const owner = String(facts['flat.reed.multi_path_owner'].value);
const share = String(facts['flat.reed.multi_path_one_level_share'].value);
const owners = reed.expected['1920-12-31'].length;
const found = Number(facts['flat.reed.one_level_owners'].value);
const [num, den] = share.split('/').map(BigInt);
const missing = `${den - num}/${den}`;
const teaserText = `One hop finds ${found} of ${owners} owners.`;
const oneLevel = (date: string) => `On ${date}, ${teaserText.toLowerCase()}`;
const toggleName = 'One hop vs every hop';

function compare(page: Page) {
  return page.getByRole('region', { name: 'One hop against every hop', exact: true });
}

// The one-hop count, a status that stays mounted while One hop is on.
function count(page: Page) {
  return page.locator('.one-hop').getByRole('status');
}

// A labelled button, not a box to tick: a visible border, a full-size target, and a pressed state
// shown by an underline as well as the fill, so it doesn't rest on color.
test('the one-hop switch is a labelled button with a pressed state not shown by color alone', async ({ page }, testInfo) => {
  await page.goto('./#/');
  await expectReady(page);
  const toggle = page.getByRole('button', { name: toggleName, exact: true });
  await expect(toggle).toHaveAttribute('aria-pressed', 'false');
  const { width, height } = (await toggle.boundingBox())!;
  expect(Math.min(width, height)).toBeGreaterThanOrEqual(24);
  const style = (property: string) => toggle.evaluate((element, name) => getComputedStyle(element).getPropertyValue(name), property);
  expect(await style('border-top-style')).toBe('solid');
  expect(await style('text-decoration-line')).toBe('none');
  // No checkbox square drawn before the label.
  expect(await toggle.evaluate((element) => getComputedStyle(element, '::before').content)).toMatch(/^(none|normal)$/);
  await toggle.click();
  await expect(toggle).toHaveAttribute('aria-pressed', 'true');
  await expect(compare(page)).toBeVisible();
  expect(await style('text-decoration-line')).toBe('underline');
  await expectAccessible(page, testInfo);
});

test('the one-hop count is visible with the comparison closed and agrees with the open comparison', async ({ page }, testInfo) => {
  expect(holdings.split(every)).toHaveLength(2);
  await page.goto('./#/?asof=1920-12-31');
  await expectReady(page);
  const toggle = page.getByRole('button', { name: toggleName, exact: true });
  const teaser = page.locator('.one-hop-teaser');
  await expect(toggle).toHaveAttribute('aria-pressed', 'false');
  await expect(compare(page)).toHaveCount(0);
  await expect(teaser).toBeVisible();
  await expect(teaser).toHaveText(teaserText);
  const closedCount = await teaser.innerText();

  await toggle.click();
  await expect(toggle).toHaveAttribute('aria-pressed', 'true');
  await expect(teaser).toHaveCount(0);
  const section = compare(page);
  // One hop finds J. C. Reed's first half; every other share passed on again and goes unfound.
  await expect(count(page)).toHaveText(`On December 31, 1920, ${closedCount.toLowerCase()}`);
  await expect(section.locator('[data-one-hop-owner]')).toHaveText([`${owner} ${share}`]);
  await expect(section.locator('[data-one-hop-missing]')).toHaveText(`Not found ${missing}`);
  // Every owner one hop misses is named beside the count, as a ghost: the export's own owners after
  // the 1920 death, less the one one hop finds.
  const names = new Map(reed.facts.people.map(({ id, name }) => [id, name]));
  const ghosts = section.getByRole('list', { name: 'Owners one hop misses' }).getByRole('listitem');
  await expect(ghosts).toHaveCount(owners - found);
  expect((await ghosts.allTextContents()).sort()).toEqual(reed.expected['1920-12-31']
    .map(({ owner: id }) => names.get(id)!).filter((name) => name !== owner).sort());
  // The two patterns differ by the quantifier only, and the every-hop one is holdings.cypher's.
  await expect(section.locator('code')).toHaveText(['-[:PASSED_TO]->{0,1}', every]);
  await expect(section.locator('mark')).toHaveText(['{0,1}', '{0,30}']);
  // The real bar still follows every death.
  await expect(page.locator('[data-holdings-asof="1920-12-31"] > li')).toHaveCount(8);
  await expect(page.locator('[data-owner="jc-reed"]')).toHaveAttribute('data-num', '5');
  await expectAccessible(page, testInfo);

  await toggle.click();
  await expect(toggle).toHaveAttribute('aria-pressed', 'false');
  await expect(section).toHaveCount(0);
  await expect(teaser).toHaveText(teaserText);

  // Turned on again, the strip lays out its two halves side by side, each half as wide as the other.
  await toggle.click();
  const halves = section.locator('.one-hop-strip > span');
  await expect(halves).toHaveCount(2);
  const [first, second] = await Promise.all([halves.nth(0).boundingBox(), halves.nth(1).boundingBox()]);
  expect(second!.y).toBe(first!.y);
  expect(Math.abs(second!.width - first!.width)).toBeLessThanOrEqual(1);
});

test('the comparison reads the date and the family on screen', async ({ page }) => {
  await page.goto('./#/?asof=1920-12-31');
  await expectReady(page);
  await page.getByRole('button', { name: toggleName, exact: true }).click();
  const status = count(page);
  await expect(status).toHaveText(oneLevel('December 31, 1920'));
  // Marks the status element, to show below that an edit keeps the same element (so it is announced).
  await status.evaluate((element) => { element.setAttribute('data-kept', ''); });

  // Before the 1920 death only the first death has happened, so one hop finds every owner.
  await page.getByRole('slider', { name: 'Year' }).press('ArrowLeft');
  await expect(page.locator('[data-holdings-asof="1919-12-31"]')).toBeVisible();
  await expect(status).toHaveText(`On December 31, 1919, one hop finds all ${reed.expected['1899-12-31'].length} owners.`);
  await page.getByRole('slider', { name: 'Year' }).press('ArrowRight');
  await expect(status).toHaveText(oneLevel('December 31, 1920'));

  // An edit re-reads the edited graph: the late heir makes nine owners, and one hop still finds one.
  await page.getByRole('button', { name: 'Add a late heir', exact: true }).click();
  await page.getByRole('dialog', { name: 'Add a late heir' }).getByRole('button', { name: 'Yes', exact: true }).click();
  await expect(page.getByRole('heading', { level: 1 })).toContainText('9 owners');
  await expect(status).toHaveText('On December 31, 1920, one hop finds 1 of 9 owners.');
  await expect(status).toHaveAttribute('data-kept', '');
});

test('refused dates and fully refused families show no one-hop result', async ({ page }) => {
  await page.goto('./#/?asof=1920-06-01');
  await expectReady(page);
  await expectFoldedCode(page.locator('[data-holdings-asof="1920-06-01"]'), 'as_of_unclear');
  // The switch stays in place along the timeline, but there are no shares to compare on this date.
  const toggle = page.getByRole('button', { name: toggleName, exact: true });
  const teaser = page.locator('.one-hop-teaser');
  await expect(toggle).toHaveAttribute('aria-pressed', 'false');
  await expect(teaser).toHaveCount(0);
  await toggle.click();
  await expect(toggle).toHaveAttribute('aria-pressed', 'true');
  await expect(compare(page)).toHaveCount(0);
  await expect(page.getByRole('alert').filter({ hasText: 'one-hop' })).toHaveCount(0);
  // A clear date reads it.
  await page.getByRole('slider', { name: 'Year' }).press('End');
  await expect(count(page)).toHaveText(oneLevel('December 31, 1921'));
  await toggle.click();
  await expect(teaser).toHaveText(teaserText);

  // Going back to the refused date clears the earlier result.
  await page.goto('./#/?family=reed-v-norman&asof=1920-06-01');
  await expect(page.locator('[data-holdings-asof="1920-06-01"]')).toBeVisible();
  await expect(teaser).toHaveCount(0);

  await page.goto('./#/?family=bell-v-carter');
  await expectReady(page);
  await expect(page.getByRole('heading', { level: 1 })).toBeVisible();
  await expect(toggle).toHaveCount(0);
  await expect(teaser).toHaveCount(0);
});

test('the comparison stays on screen through a replay', async ({ page }) => {
  test.setTimeout(60_000);
  await page.emulateMedia({ reducedMotion: 'no-preference' });
  await page.goto('./#/?asof=1920-12-31');
  await expectReady(page);
  await page.getByRole('button', { name: toggleName, exact: true }).click();
  await expect(count(page)).toHaveText(oneLevel('December 31, 1920'));
  const replayLabel = await page.locator('.replay-action').textContent();

  // Sample every frame of the replay: the comparison never leaves, and the start (the first holding,
  // before any death) is its own one owner.
  const { frames, ended } = await page.evaluate(async (replayLabel) => {
    const button = document.querySelector<HTMLButtonElement>('.replay-action')!;
    const seen: { year: string; shown: boolean; text: string }[] = [];
    button.click();
    let finished: boolean;
    do {
      await new Promise(requestAnimationFrame);
      const section = document.querySelector('[aria-label="One hop against every hop"]');
      seen.push({
        year: document.querySelector('.date-slider label strong')?.textContent ?? '',
        shown: !!section,
        text: document.querySelector('.one-hop [role="status"]')?.textContent ?? '',
      });
      finished = button.textContent === replayLabel && seen.length > 10;
    } while (!finished && seen.length < 2000);
    return { frames: seen, ended: finished };
  }, replayLabel);
  // The replay ran to its end: the button reads its first label again.
  expect(ended).toBe(true);
  expect(frames.length).toBeGreaterThan(10);
  expect(frames.filter(({ shown }) => !shown)).toEqual([]);
  // Each reading names its own date: the first holding has one owner, a date before Rachel Norman
  // Reed's death finds both owners, and her death leaves one hop finding one of eight.
  const texts = new Set(frames.map(({ text }) => text));
  expect(texts).toContain('Before any death, one hop finds the one owner.');
  expect(texts).toContain(oneLevel('December 31, 1920'));
  // A dated reading between the two, and the 1920 reading once the replay has ended.
  expect([...texts].filter((text) => text.endsWith('one hop finds all 2 owners.')).length).toBeGreaterThan(0);
  expect(frames.at(-1)!.text).toBe(oneLevel('December 31, 1920'));
  for (const text of texts) {
    const year = /^On \w+ \d+, (\d{4}), one hop finds /.exec(text)?.[1];
    if (text === 'Before any death, one hop finds the one owner.') continue;
    expect(year, text).toBeDefined();
    expect(text).toBe(Number(year) < 1920 ? `On December 31, ${year}, one hop finds all 2 owners.`
      : oneLevel('December 31, 1920'));
  }
});

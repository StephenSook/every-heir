import { execFileSync } from 'node:child_process';
import { readFileSync } from 'node:fs';
import { expect, test, type Page } from '@playwright/test';
import { expectedHoldings, parseExport } from '../../src/engine/verify';
import { expectAccessible, expectAccessibleFromTop, expectReady } from './privacy';

const reed = parseExport(readFileSync(new URL('../../../data/export/reed-v-norman.json', import.meta.url), 'utf8'));
const asof = Object.keys(reed.expected).sort().at(-1)!;
const holdings = expectedHoldings(reed, asof);
const names = new Map(reed.facts.people.map(({ id, name }) => [id, name]));

function shareButton(page: Page, owner: string) {
  return page.locator(`[data-owner="${owner}"]`).getByRole('button');
}

// Waits until a smooth scroll has stopped, so a check reads where the page ends up, not where it began.
// page.evaluate awaits the promise; waitForFunction would take the promise itself as a pass.
async function settleScroll(page: Page) {
  await expect.poll(() => page.evaluate(() => new Promise<boolean>((resolve) => {
    const y = window.scrollY;
    setTimeout(() => resolve(window.scrollY === y), 200);
  }))).toBe(true);
}

// On a desktop, choosing an owner brings the bar to just under the header, with the chosen segment
// and the path's sum in the same view.
async function expectPathInView(page: Page) {
  await settleScroll(page);
  const strip = page.locator('.land-stage > .land-strip');
  await expect(page.locator('[data-share-path] [data-path-sum]')).toBeInViewport({ ratio: 1 });
  await expect(strip.locator('.land-selected')).toBeInViewport({ ratio: 1 });
  await expect.poll(() => strip.evaluate((bar) => {
    const header = document.querySelector('.site-header')!.getBoundingClientRect().bottom;
    const top = bar.getBoundingClientRect().top;
    return top >= header - 1 && top <= header + 40;
  })).toBe(true);
}

test('every Reed owner path shows the same lines as the holdings CLI', async ({ page }) => {
  const date = '1920-12-31';
  const output = execFileSync('uv', ['run', '--frozen', 'everyheir', 'holdings', '--family', 'reed-v-norman', '--asof', date], {
    cwd: new URL('../../../', import.meta.url), encoding: 'utf8',
  });
  const owners = new Map<string, { name: string; paths: string[][] }>();
  let current: { name: string; paths: string[][] } | undefined;
  for (const line of output.split('\n')) {
    const header = /^ {2}(\S+) +\d+\/\d+ +(.+)$/.exec(line);
    if (header) {
      current = { name: header[2], paths: [] };
      owners.set(header[1], current);
    } else if (line === '  original holder' || line.startsWith('  via ')) {
      if (!current) throw new Error(`CLI path has no owner: ${line}`);
      const ancestors = line.startsWith('  via ') ? line.slice('  via '.length).split(', then ') : [];
      current.paths.push([...ancestors, current.name]);
    }
  }
  expect(owners.size).toBeGreaterThan(0);

  await page.goto(`./#/?asof=${date}`);
  await expectReady(page);
  await expect(page.locator(`[data-holdings-asof="${date}"]`)).toBeVisible();
  const ownerRows = page.locator('.land-owners [data-owner]');
  await expect(ownerRows).toHaveCount(owners.size);
  const panel = page.locator('[data-share-path]');
  for (const [id, { name, paths }] of owners) {
    expect(paths.length, id).toBeGreaterThan(0);
    await page.locator(`.land-owners [data-owner="${id}"]`).getByRole('button').click();
    await expect(panel.getByRole('heading', { name, exact: true })).toBeVisible();
    const lines = panel.locator('.path-line');
    await expect(lines).toHaveCount(paths.length);
    const actual = await lines.evaluateAll((sections) => sections.map((section) => [
      section.querySelector('.path-origin')?.firstChild?.textContent?.trim(),
      ...Array.from(section.querySelectorAll('.path-step'), (step) => step.textContent?.trim()),
    ]));
    expect(actual, id).toEqual(paths);
    await panel.getByRole('button', { name: 'Close path' }).click();
    await expect(panel).toHaveCount(0);
  }
});

test('each_step_names_the_death_and_the_era', async ({ page }) => {
  const death = reed.deaths.find(({ person }) => person === 'jj-reed')!;
  const rules = parseExport(readFileSync(new URL('../../../data/export/rules-only.json', import.meta.url), 'utf8'));
  const rule = rules.store?.nodes.find(({ labels, properties }) =>
    labels.includes('Rule') && properties.id === death.era);
  const title = rule?.properties.title;
  if (typeof title !== 'string' || !title) throw new Error(`Missing rule title for ${death.era}.`);
  const wording = `J. J. Reed died between January 1, 1898 and December 31, 1899. ${title}.`;

  await page.goto('./#/owner/jc-reed?asof=1920-12-31');
  await expectReady(page);
  const line = page.locator('[data-share-path] .path-line').nth(1);
  await expect(line.locator('[data-path-step]').first().getByText(wording, { exact: true })).toBeVisible();

  await page.goto('./#/worksheet?asof=1920-12-31');
  await expectReady(page);
  const printedLine = page.locator('[data-worksheet-owner="jc-reed"] [data-worksheet-line]').nth(1);
  await expect(printedLine.locator('ol > li').first().getByText(wording, { exact: true })).toBeVisible();
});

test('jc_reed_has_two_lines_summing_to_five_eighths', async ({ page, viewport }, testInfo) => {
  const errors: string[] = [];
  page.on('pageerror', (error) => errors.push(error.message));
  await page.goto('./');
  await expectReady(page);
  const family = page.getByRole('region', { name: 'Family' });
  const card = family.getByRole('button', { name: /J\. C\. Reed/ });
  await card.click();

  const panel = page.locator('[data-share-path]');
  await expect(panel.getByRole('heading', { name: names.get('jc-reed') })).toBeVisible();
  const holding = holdings.find(({ owner }) => owner === 'jc-reed')!;
  expect([holding.num, holding.den, holding.paths]).toEqual([5n, 8n, 2n]);
  const direct = reed.deaths[0].shares.find(({ heir }) => heir === 'jc-reed')!;
  const viaRachel = reed.deaths[1].shares.find(({ heir }) => heir === 'jc-reed')!;
  expect([direct.num, direct.den, viaRachel.num, viaRachel.den]).toEqual(['1', '2', '1', '4']);
  await expect(panel.locator('[data-line-product]')).toHaveText(['1/2', '1/8']);
  await expect(panel.locator('[data-path-sum]')).toHaveText('1/2 + 1/8 = 5/8');
  expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBe(0);
  expect(errors).toEqual([]);
  // Opening the path can scroll the page smoothly. Once it settles, the buttons above the bar sit
  // off the top and under the sticky header, and axe counts the off-screen part as a visible strip
  // too small to tap, so it reads the page from the top.
  await settleScroll(page);
  await page.evaluate(() => window.scrollTo(0, 0));
  await expectAccessible(page, testInfo);
  if (viewport && viewport.width <= 899) await page.keyboard.press('Escape');
  else await panel.getByRole('button', { name: 'Close path' }).click();
  await expect(panel).toHaveCount(0);
  await expect(card).toBeFocused();

  await page.getByRole('button', { name: 'Previous death' }).click();
  await expect(shareButton(page, 'jc-reed')).toHaveText('J. C. Reed 1/2');
  await card.click();
  await expect(panel.locator('[data-line-product]')).toHaveText(['1/2']);
  await expect(panel.locator('[data-path-step]')).toHaveCount(1);
  await panel.getByRole('button', { name: 'Close path' }).click();

  await page.getByRole('slider', { name: 'Year' }).press('Home');
  // The first year is the start, before any recorded death: J. J. Reed holds the whole tract.
  await expect(page.locator('.land-case').getByText('Before any recorded death', { exact: true })).toBeVisible();
  await expect(shareButton(page, 'jj-reed')).toHaveText('J. J. Reed 1/1');
  await expect(panel).toHaveCount(0);
  await expect(panel.locator('[data-path-step]')).toHaveCount(0);
});

// The owners come before the family in the reading order, so they sit on the left on a desktop and
// Tab moves from the last owner to the family's first card.
test('on a desktop the owners sit left of the family, in the order Tab takes them', async ({ page, viewport, browserName }) => {
  test.skip(!viewport || viewport.width < 900, 'Desktop layout only');
  await page.goto('./');
  await expectReady(page);
  const owners = page.locator('.land-owners');
  const family = page.getByRole('region', { name: 'Family' });
  const [left, right] = await Promise.all([owners.boundingBox(), family.boundingBox()]);
  expect(left!.x + left!.width).toBeLessThanOrEqual(right!.x);
  expect(await owners.evaluate((list) => !!(list.compareDocumentPosition(document.querySelector('.family')!)
    & Node.DOCUMENT_POSITION_FOLLOWING))).toBe(true);
  // WebKit's Tab skips buttons unless the system setting says otherwise; the order above holds there too.
  if (browserName === 'webkit') return;
  // The last stop in the owners is the last owner's court Quote, where it has one.
  await owners.locator('button, summary').last().focus();
  await page.keyboard.press('Tab');
  await expect(family.getByRole('button').first()).toBeFocused();
});

// J. B. Norman's 1/8 came down one line: J. J. Reed's 1899 death to his widow, then her 1920 death
// to her son by her first marriage, along the dashed line the record names only her for.
test("the family chart sweeps the owner's PASSED_TO steps in the order the deaths happened", async ({ page, viewport }) => {
  test.skip(!viewport || viewport.width < 900, 'The family chart draws its lines on a desktop only');
  await page.goto('./');
  await expectReady(page);
  const family = page.getByRole('region', { name: 'Family' });
  await family.getByRole('button', { name: /J\. B\. Norman/ }).click();
  const passed = family.locator('.family-edges > .family-passed > polyline');
  await expect(passed).toHaveCount(2);
  expect(await passed.evaluateAll((lines) => lines.map((line) => line.getAttribute('data-passed'))))
    .toEqual(['jj-reed>rachel-norman-reed', 'rachel-norman-reed>jb-norman']);
  // The sweep sits under the chart's own lines, so the dashed line stays dashed on top of it.
  expect(await family.locator('.family-edges > *').first().getAttribute('class')).toBe('family-passed');
  await expect(passed.first()).toHaveCSS('animation-name', 'family-pass');
  await expect(passed.last()).toHaveCSS('animation-delay', '0.5s');
  // Once drawn, each step reaches its heir.
  await expect.poll(() => passed.evaluateAll((lines) => lines.map((line) => getComputedStyle(line).strokeDashoffset)))
    .toEqual(['0px', '0px']);

  // His widow's step runs along the marriage line, from his card to hers.
  const ends = (key: string) => family.locator(`[data-passed="${key}"]`).evaluate((line) => {
    const points = line.getAttribute('points')!.split(' ').map((pair) => pair.split(',').map(Number));
    return { first: points[0], last: points.at(-1)! };
  });
  const toWidow = await ends('jj-reed>rachel-norman-reed');
  expect(toWidow.first[0]).toBeLessThan(toWidow.last[0]);
  expect(toWidow.first[1]).toBe(toWidow.last[1]);

  // Chosen straight after, J. C. Reed gets a sweep of his own, drawn again from the start, and each
  // parent's step to him starts at that parent's own card, not between them.
  await passed.first().evaluate((line) => line.setAttribute('data-earlier-sweep', ''));
  await family.getByRole('button', { name: /J\. C\. Reed/ }).click();
  await expect(passed).toHaveCount(3);
  await expect(family.locator('[data-earlier-sweep]')).toHaveCount(0);
  const fromFather = await ends('jj-reed>jc-reed');
  const fromMother = await ends('rachel-norman-reed>jc-reed');
  expect(fromFather.first).toEqual(toWidow.first);
  expect(fromMother.first).toEqual(toWidow.last);
  expect(fromFather.last).toEqual(fromMother.last);

  await page.getByRole('button', { name: 'Close path' }).click();
  await expect(passed).toHaveCount(0);
});

test('the PASSED_TO sweep is drawn still for a reader who asks for less motion', async ({ page, viewport }) => {
  test.skip(!viewport || viewport.width < 900, 'The family chart draws its lines on a desktop only');
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.goto('./');
  await expectReady(page);
  const family = page.getByRole('region', { name: 'Family' });
  await family.getByRole('button', { name: /J\. B\. Norman/ }).click();
  const passed = family.locator('.family-passed > polyline');
  await expect(passed).toHaveCount(2);
  await expect(passed.first()).toHaveCSS('animation-name', 'none');
  await expect(passed.last()).toHaveCSS('stroke-dashoffset', '0px');
});

test('desktop path brings the arithmetic into view under the land bar', async ({ page, viewport }) => {
  test.skip(!viewport || viewport.width < 900, 'Desktop path only');
  const transfers = ["× 1/2 of J. J. Reed's 1/1", "× 1/4 of Rachel Norman Reed's 1/2"];
  const product = '1/1 × 1/2 × 1/4 = 1/8';
  await page.goto('./#/?asof=1920-12-31');
  await expectReady(page);
  await expect(page.locator('[data-holdings-asof="1920-12-31"]')).toBeVisible();
  const row = page.locator('.land-owners [data-owner="jc-reed"] button');
  await expect(row).toBeInViewport();
  expect(await page.evaluate(() => window.scrollY)).toBe(0);
  // At 1440 x 900 the first owner row starts just above the fold, under the replay line. A reader
  // clicks the part they can see. Playwright's own click would first scroll a part-hidden target
  // (Firefox moves it far past the bar), so this clicks the visible part where the page stands.
  const box = (await row.boundingBox())!;
  const visibleBottom = Math.min(box.y + box.height, viewport!.height);
  expect(visibleBottom - box.y).toBeGreaterThanOrEqual(8);
  await page.mouse.click(box.x + box.width / 2, (box.y + visibleBottom) / 2);

  const panel = page.locator('[data-share-path]');
  const title = panel.getByRole('heading', { name: 'J. C. Reed', exact: true });
  await expect(title).toBeFocused();
  await expect(title).toBeInViewport();
  await expectPathInView(page);
  const landBar = page.locator('.land-stage > .land-strip');
  const selected = landBar.locator('.land-selected');
  await expect(selected).toHaveAttribute('data-segment-owners', '["jc-reed"]');
  await expect(page.locator('.land-rail')).toHaveCSS('position', 'sticky');

  const lines = panel.locator('.path-line');
  await expect(lines).toHaveCount(2);
  const line = lines.nth(1);
  for (const [index, wording] of transfers.entries()) {
    const step = line.locator('[data-path-step]').nth(index);
    await expect(step.getByText(index === 0 ? 'Rachel Norman Reed' : 'J. C. Reed', { exact: true })).toBeVisible();
    await expect(step.getByText(wording, { exact: true })).toBeVisible();
  }
  await expect(line.getByText(product, { exact: true })).toBeVisible();
  await expect(line.locator('[data-line-product]')).toHaveText('1/8');
  const allSteps = panel.locator('[data-path-step]');
  await expect(allSteps).toHaveCount(3);
  // Each line shows the write that stored its shares and the read that multiplied them.
  for (const pathLine of await lines.all()) {
    for (const name of ['Show the write', 'Show the read']) {
      await expect(pathLine.getByRole('button', { name, exact: true })).toHaveCount(1);
    }
  }
  await expect(allSteps.getByRole('button', { name: /^Show the (write|read)$/ })).toHaveCount(0);

  const showWrite = line.getByRole('button', { name: 'Show the write', exact: true });
  await expect(showWrite).toHaveAttribute('aria-expanded', 'false');
  await showWrite.click();
  const write = line.locator('[data-write-shares]');
  await expect(write).toBeVisible();
  expect(await write.textContent()).toBe(readFileSync(new URL('../../../cypher/write_shares.cypher', import.meta.url), 'utf8').trim());
  await expect(line.getByText('Source hash', { exact: true })).toHaveCount(2);
  await line.getByRole('button', { name: 'Hide the write', exact: true }).click();
  await expect(write).toBeHidden();

  // The read is holdings.cypher, the exact text the worker runs for the date on screen.
  const read = line.locator('[data-holdings-read]');
  await expect(read).toBeHidden();
  const showRead = line.getByRole('button', { name: 'Show the read', exact: true });
  await expect(showRead).toHaveAttribute('aria-expanded', 'false');
  await showRead.click();
  await expect(read).toBeVisible();
  expect(await read.textContent()).toBe(readFileSync(new URL('../../../cypher/holdings.cypher', import.meta.url), 'utf8'));
  await expect(line.getByText('holdings.cypher', { exact: true })).toBeVisible();
  await expect(line.getByRole('button', { name: 'Hide the read', exact: true })).toHaveAttribute('aria-expanded', 'true');
  await line.getByRole('button', { name: 'Hide the read', exact: true }).click();
  await expect(read).toBeHidden();

  for (const step of await allSteps.all()) {
    const reading = step.locator('[data-quote-key]');
    const toggle = step.getByRole('button', { name: 'Read the full rule', exact: true });
    await expect(toggle).toHaveAttribute('aria-expanded', 'false');
    const { height, lineHeight } = await reading.evaluate((quote) => ({
      height: quote.getBoundingClientRect().height,
      lineHeight: parseFloat(getComputedStyle(quote).lineHeight),
    }));
    expect(height).toBeLessThanOrEqual(3 * lineHeight + 1);
    await toggle.click();
    const collapse = step.getByRole('button', { name: 'Show less', exact: true });
    await expect(collapse).toHaveAttribute('aria-expanded', 'true');
    expect(await reading.evaluate((quote) => quote.getBoundingClientRect().height)).toBeGreaterThan(height);
    await collapse.click();
    await expect(toggle).toHaveAttribute('aria-expanded', 'false');
  }

  await page.goto('./#/worksheet');
  await expectReady(page);
  const printedLine = page.locator('[data-worksheet-owner="jc-reed"] [data-worksheet-line]').nth(1);
  for (const wording of transfers) await expect(printedLine.getByText(wording, { exact: true })).toBeVisible();
  await expect(printedLine.getByText(product, { exact: true })).toBeVisible();
  await expect(printedLine.getByRole('button', { name: 'Read the full rule', exact: true })).toHaveCount(0);
  const readings = printedLine.locator('[data-quote-key]');
  await expect(readings).toHaveCount(2);
  for (const reading of await readings.all()) {
    const key = await reading.getAttribute('data-quote-key');
    const quote = reed.quotes.find(({ era, id }) => `${era}/${id}` === key)!;
    expect(await reading.textContent()).toBe(quote.reading_text);
    expect(await reading.evaluate((element) => element.scrollHeight - element.clientHeight)).toBeLessThanOrEqual(1);
  }
});

test('laptop_path_opens_in_view_from_the_bar_and_the_owner_route', async ({ page, viewport }, testInfo) => {
  test.skip(!viewport || viewport.width < 900, 'Desktop path only');
  // The size where the panel used to open below the fold. The owner list starts below the fold
  // here, so the test chooses from the bar, which is on screen. Reduced motion makes the scroll
  // instant, so each check reads where the page ends up.
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.setViewportSize({ width: 1280, height: 720 });
  await page.goto('./#/?asof=1920-12-31');
  await expectReady(page);
  await expect(page.locator('[data-holdings-asof="1920-12-31"]')).toBeVisible();
  const strip = page.locator('.land-stage > .land-strip');
  const segment = (owner: string) => strip.locator(`[data-segment-owners='["${owner}"]']`);
  await expect(segment('jc-reed')).toBeInViewport({ ratio: 1 });
  expect(await page.evaluate(() => window.scrollY)).toBe(0);
  await segment('jc-reed').click();
  await expect(page.locator('[data-share-path]').getByRole('heading', { name: 'J. C. Reed', exact: true })).toBeFocused();
  await expectPathInView(page);

  // With the bar already under the header, another owner opens in the same place: no jump.
  const scrollY = await page.evaluate(() => window.scrollY);
  const other = reed.expected[asof].map(({ owner }) => owner).find((owner) => owner !== 'jc-reed')!;
  // A mouse click where the segment is: locator.click() scrolls the page itself before clicking.
  const box = (await segment(other).boundingBox())!;
  await page.mouse.click(box.x + box.width / 2, box.y + box.height / 2);
  await expect(page.getByRole('dialog', { name: names.get(other), exact: true }).locator('.path-result')).toBeInViewport({ ratio: 1 });
  expect(await page.evaluate(() => window.scrollY)).toBe(scrollY);

  // The judge path's step 2 link opens the owner route, which also brings the path into view.
  await page.goto('./#/judge');
  await expectReady(page);
  await page.goto('./#/owner/jc-reed?asof=1920-12-31');
  await expect(page.locator('[data-share-path]').getByRole('heading', { name: 'J. C. Reed', exact: true })).toBeVisible();
  await expectPathInView(page);
  // axe counts controls half under the sticky header as too small, so it reads the page from the top.
  await page.evaluate(() => window.scrollTo(0, 0));
  await expectAccessible(page, testInfo);

  // An owner link followed from an unclear date opens the panel only when the clear date's holdings
  // arrive, and still brings it into view.
  await page.goto('./#/?asof=1898-12-31');
  await expect(page.locator('[data-holdings-asof="1898-12-31"]')).toBeVisible();
  await expect(page.locator('[data-share-path]')).toHaveCount(0);
  await page.goto('./#/owner/jc-reed?asof=1920-12-31');
  await expect(page.locator('[data-share-path]').getByRole('heading', { name: 'J. C. Reed', exact: true })).toBeVisible();
  await expectPathInView(page);
});

test('a_short_desktop_window_shows_the_path_rather_than_the_bar', async ({ page, viewport }) => {
  test.skip(!viewport || viewport.width < 900, 'Desktop path only');
  // Too short for the bar and the start of the path together.
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.setViewportSize({ width: 1280, height: 360 });
  await page.goto('./#/?asof=1920-12-31');
  await expectReady(page);
  await expect(page.locator('[data-holdings-asof="1920-12-31"]')).toBeVisible();
  // The keyboard path: the owner row's button, pressed with Enter.
  await shareButton(page, 'jc-reed').focus();
  await page.keyboard.press('Enter');
  const panel = page.getByRole('dialog', { name: 'J. C. Reed', exact: true });
  const title = panel.getByRole('heading', { name: 'J. C. Reed', exact: true });
  await expect(title).toBeFocused();
  await settleScroll(page);
  await expect(panel.locator('[data-path-sum]')).toBeInViewport({ ratio: 1 });
  await expect.poll(() => title.evaluate((heading) =>
    heading.getBoundingClientRect().top >= document.querySelector('.site-header')!.getBoundingClientRect().bottom)).toBe(true);
});

test('a_click_on_the_bar_opens_that_owners_path', async ({ page, viewport }, testInfo) => {
  await page.goto('./#/?asof=1920-12-31');
  await expectReady(page);
  await expect(page.locator('[data-holdings-asof="1920-12-31"]')).toBeVisible();
  const strip = page.locator('.land-stage > .land-strip');
  const segment = strip.locator('[data-segment-owners=\'["jc-reed"]\']');
  await expect(segment).toHaveCSS('cursor', 'pointer');
  await segment.click();
  const panel = page.getByRole('dialog', { name: 'J. C. Reed', exact: true });
  await expect(panel.locator('[data-path-sum]')).toHaveText('1/2 + 1/8 = 5/8');
  await expect(segment).toHaveClass(/land-selected/);
  const row = shareButton(page, 'jc-reed');
  await expect(row).toHaveAttribute('aria-expanded', 'true');
  // The click brings the bar under the header with a smooth scroll; axe reads the settled page from
  // the top (the buttons above the bar end off-screen and under the header, which axe misreads).
  await settleScroll(page);
  await page.evaluate(() => window.scrollTo(0, 0));
  await expectAccessible(page, testInfo);
  // Close returns focus to the owner row, the control the bar stands in for.
  if (viewport && viewport.width <= 899) await page.keyboard.press('Escape');
  else await panel.getByRole('button', { name: 'Close path' }).click();
  await expect(panel).toHaveCount(0);
  await expect(row).toBeFocused();

  // On a desktop a second click on the chosen segment closes the path, as the owner row does. A
  // phone's path is a modal sheet over the bar.
  if (viewport && viewport.width <= 899) return;
  await segment.click();
  await expect(panel).toBeVisible();
  await segment.click();
  await expect(panel).toHaveCount(0);
});

// Escape closes an owner's path on any screen, as Close does, and focus goes back to the control
// that opened it. On a desktop the path is not modal, so Escape works with focus anywhere on the
// land, but a modal on top (the menu) takes the Escape for itself.
test('escape_closes_the_path_and_returns_focus_to_its_opener', async ({ page, viewport }) => {
  await page.goto('./#/?asof=1920-12-31');
  await expectReady(page);
  const panel = page.locator('[data-share-path]');
  const heading = panel.getByRole('heading', { name: 'J. C. Reed', exact: true });
  const row = shareButton(page, 'jc-reed');
  await row.click();
  await expect(heading).toBeFocused();
  await page.keyboard.press('Escape');
  await expect(panel).toHaveCount(0);
  await expect(row).toBeFocused();
  await expect(row).toHaveAttribute('aria-expanded', 'false');

  const card = page.getByRole('region', { name: 'Family' }).getByRole('button', { name: /J\. C\. Reed/ });
  await card.click();
  await expect(heading).toBeFocused();
  await page.keyboard.press('Escape');
  await expect(panel).toHaveCount(0);
  await expect(card).toBeFocused();

  // A path opened from its own address closes back to the land's address.
  await page.goto('./#/owner/jc-reed?asof=1920-12-31');
  await expectReady(page);
  await expect(heading).toBeFocused();
  await page.keyboard.press('Escape');
  await expect(panel).toHaveCount(0);
  await expect(page).not.toHaveURL(/#\/owner\//);
  // No row or card opened it, so focus lands on the land's answer heading, not the page body.
  await expect(page.locator('#land h1')).toBeFocused();

  if (viewport && viewport.width <= 899) return;
  await page.goto('./#/?asof=1920-12-31');
  await expectReady(page);
  await row.click();
  await expect(heading).toBeFocused();
  // Focus off the panel, on the land's heading: Escape still closes the path.
  await page.getByRole('main').getByRole('heading', { level: 1 }).focus();
  await page.keyboard.press('Escape');
  await expect(panel).toHaveCount(0);
  await expect(row).toBeFocused();

  // The menu over an open path closes on Escape alone; the path stays.
  await row.click();
  await expect(panel).toBeVisible();
  const menu = page.getByRole('dialog', { name: 'Menu' });
  await page.getByRole('button', { name: 'Menu', exact: true }).click();
  await expect(menu).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(menu).toBeHidden();
  await expect(panel).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(panel).toHaveCount(0);
});

function committedStatutes() {
  const code = `
import json
from pathlib import Path
from everyheir.store import content
nodes = [json.loads(row).get("node") for row in content(Path("data/every-heir.rl"))]
print(json.dumps({n["props"]["id"]: n["props"] for n in nodes if n and "Quote" in n["labels"]}))
`;
  return JSON.parse(execFileSync('uv', ['run', '--frozen', 'python', '-I', '-c', code], {
    cwd: new URL('../../../', import.meta.url), encoding: 'utf8',
  })) as Record<string, { text: string; url: string; sha256: string }>;
}

test('every_step_shows_a_statute_line', async ({ page }, testInfo) => {
  const sourceNodes = committedStatutes();
  const quotes = new Map(reed.quotes.map((quote) => [`${quote.era}/${quote.id}`, quote]));
  expect(reed.quotes.some(({ text, reading_text }) => text !== reading_text)).toBe(true);
  await page.goto('./');
  await expectReady(page);
  for (const holding of holdings) {
    await shareButton(page, holding.owner).click();
    const panel = page.locator('[data-share-path]');
    await expect(panel.getByRole('heading', { name: names.get(holding.owner) })).toBeVisible();
    await expect(panel.locator('[data-line-product]')).toHaveCount(Number(holding.paths));
    const steps = panel.locator('[data-path-step]');
    expect(await steps.count(), holding.owner).toBeGreaterThan(0);
    for (const step of await steps.all()) {
      const from = await step.getAttribute('data-from');
      const to = await step.getAttribute('data-to');
      const death = reed.deaths.find(({ person }) => person === from)!;
      const share = death.shares.find(({ heir }) => heir === to)!;
      const k = `${death.era}/${share.quote_id}`;
      const quote = quotes.get(k)!;
      expect(quote, k).toBeDefined();
      const line = step.locator(`[data-quote-key="${k}"]`);
      await expect(line).toHaveAttribute('cite', quote.url);
      expect(await line.textContent(), k).toBe(quote.reading_text);
      await expect(step.getByRole('link', { name: quote.cite, exact: true })).toHaveAttribute('href', quote.url);
      const scanned = step.locator('[data-scanned-text]');
      await expect(scanned).toBeHidden();
      await step.getByText('Text as scanned', { exact: true }).click();
      await expect(scanned).toBeVisible();
      expect(await scanned.textContent(), k).toBe(quote.text);
      await step.getByText('Text as scanned', { exact: true }).click();
    }
    if (holding.owner === 'jc-reed') {
      const first = steps.first();
      const key = (await first.locator('[data-quote-key]').getAttribute('data-quote-key'))!;
      const line = panel.locator('.path-line').first();
      await line.getByRole('button', { name: 'Show the write' }).click();
      await expect(line).toContainText(sourceNodes[key].sha256.slice(0, 12));
      await expect(line).toContainText('write_shares.cypher');
      // Show the write scrolls the page part-way, which can leave a control under the sticky header.
      await expectAccessibleFromTop(page, testInfo);
    }
    await panel.getByRole('button', { name: 'Close path' }).click();
    await expect(panel).toHaveCount(0);
  }
});

test('holdings_query_uses_the_bundled_source_and_actual_parameters', async ({ page }, testInfo) => {
  const expected = readFileSync(new URL('../../../cypher/holdings.cypher', import.meta.url), 'utf8');
  const owner = 'jc-reed';
  const tract = holdings.find((row) => row.owner === owner)!.tract;
  for (const date of ['1919-12-31', asof]) {
    await page.goto(`./#/owner/${owner}?asof=${date}`);
    await expectReady(page);
    await expect(page.locator(`[data-holdings-asof="${date}"]`)).toBeAttached();
    const panel = page.locator('[data-share-path]');
    const trigger = panel.getByText('How the graph worked this out', { exact: true });
    const source = panel.locator('[data-holdings-query]');
    await expect(trigger).toBeVisible();
    await expect(source).toHaveCount(1);
    await expect(source).toBeHidden();
    await trigger.click();
    await panel.getByText('Full query', { exact: true }).click();
    await expect(source).toBeVisible();
    expect(await source.textContent()).toBe(expected);
    const params = await panel.locator('[data-holdings-params]').textContent();
    expect(JSON.parse(params!)).toEqual({ tract, as_of: date });
    await expect(panel.getByText(`Owner in the result: ${owner}`, { exact: true })).toBeVisible();
  }
  await expectAccessible(page, testInfo);
});

test('holdings_disclosure_leads_with_the_match_lines_and_the_path', async ({ page }) => {
  const date = '1920-12-31';
  const owner = 'jc-reed';
  const holding = expectedHoldings(reed, date).find((row) => row.owner === owner)!;
  const tract = reed.facts.tracts.find(({ id }) => id === holding.tract)!;
  const source = readFileSync(new URL('../../../cypher/holdings.cypher', import.meta.url), 'utf8');
  const queryLines = source.split('\n');
  const matchStart = queryLines.findIndex((line) => line.startsWith('MATCH '));
  const withStart = queryLines.findIndex((line, index) => index > matchStart && line.startsWith('WITH '));
  expect(matchStart).toBeGreaterThanOrEqual(0);
  expect(withStart).toBeGreaterThan(matchStart);

  await page.goto(`./#/owner/${owner}?asof=${date}`);
  await expectReady(page);
  await expect(page.locator(`[data-holdings-asof="${date}"]`)).toBeVisible();
  const panel = page.locator('[data-share-path]');
  const disclosure = panel.locator('details.path-query');
  await disclosure.getByText('How the graph worked this out', { exact: true }).click();
  const firstCode = disclosure.locator('pre code').first();
  await expect(firstCode).toBeVisible();
  await expect(firstCode).toHaveAttribute('data-holdings-match', '');
  expect(await firstCode.textContent()).toBe(queryLines.slice(matchStart, withStart).join('\n'));

  const pathLines = panel.locator('.path-line');
  expect(holding.paths).toBe(2n);
  await expect(pathLines).toHaveCount(Number(holding.paths));
  const expectedChains: string[] = [];
  for (const line of await pathLines.all()) {
    const steps = await line.locator('[data-path-step]').all();
    const start = await steps[0].getAttribute('data-from');
    const original = reed.facts.held.find(({ person, tract: id }) => person === start && id === tract.id)!;
    const origin = line.locator('.path-origin');
    const initial = await origin.locator('strong').innerText();
    const startName = (await origin.innerText()).slice(0, -initial.length).trim();
    expect(initial).toBe(`${original.num}/${original.den}`);
    expect(startName).toBe(names.get(original.person));
    let chain = `(${tract.name})<-[:HELD ${initial}]-(${startName})`;
    for (const step of steps) {
      const from = await step.getAttribute('data-from');
      const to = await step.getAttribute('data-to');
      const death = reed.deaths.find(({ person }) => person === from)!;
      const share = death.shares.find(({ heir }) => heir === to)!;
      const recipient = await step.locator('.path-step').innerText();
      const arithmetic = await step.locator('.path-arithmetic').innerText();
      const passed = /^× (\d+\/\d+) of /.exec(arithmetic)?.[1];
      expect(recipient).toBe(names.get(share.heir));
      expect(passed).toBe(`${share.num}/${share.den}`);
      chain += `-[:PASSED_TO ${passed}]->(${recipient})`;
    }
    expectedChains.push(chain);
  }
  // Each line also shows its own chain under its heading, outside the closed disclosure.
  const lineChains = pathLines.locator('[data-path-chain]');
  await expect(lineChains).toHaveText(expectedChains);
  expect(await lineChains.evaluateAll((codes) => codes.some((code) => code.closest('details')))).toBe(false);
  const chains = disclosure.locator('pre code').nth(1);
  await expect(chains).toBeVisible();
  await expect(chains).toHaveAttribute('data-holdings-chains', '');
  expect((await chains.textContent())?.split('\n')).toEqual(expectedChains);

  const fullQuery = disclosure.locator(':scope > details:last-child');
  await expect(fullQuery.locator(':scope > summary')).toHaveText('Full query');
  await expect(fullQuery).toHaveJSProperty('open', false);
  const fullSource = fullQuery.locator('[data-holdings-query]');
  await expect(fullSource).toHaveCount(1);
  await expect(fullSource).toBeHidden();
  expect(await fullSource.textContent()).toBe(source);
});

test('holdings_query_reports_relate_version_row_count_and_time', async ({ page }) => {
  const date = '1920-12-31';
  await page.goto(`./#/owner/jc-reed?asof=${date}`);
  await expectReady(page);
  const list = page.locator(`[data-holdings-asof="${date}"]`);
  await expect(list).toBeVisible();
  const rowCount = await list.locator('[data-owner]').count();
  expect(rowCount).toBeGreaterThan(0);

  const panel = page.locator('[data-share-path]');
  const format = /^Relate (\S+) read holdings, paths and unclear dates in this tab: (\d+) rows in (\d+(?:\.\d+)?) ms$/;
  const receipt = panel.getByText(format);
  await expect(receipt).toBeHidden();
  await panel.getByText('How the graph worked this out', { exact: true }).click();
  await expect(receipt).toBeVisible();

  const [, version, rows, queryMs] = format.exec(await receipt.innerText()) ?? [];
  expect(version).toBe(reed.relate_version);
  expect(Number(rows)).toBe(rowCount);
  expect(Number(queryMs)).toBeGreaterThan(0);
});

test('path_shows_the_readme_cli_line_for_the_date', async ({ page }) => {
  const readme = readFileSync(new URL('../../../README.md', import.meta.url), 'utf8');
  const lines: string[] = readme.match(/^DO_NOT_TRACK=1 relate --database data\/every-heir\.rl .*cypher\/holdings\.cypher.*$/gm) ?? [];
  expect(lines).toHaveLength(1);
  const [expected] = lines;
  await page.goto('./#/?asof=1920-12-31');
  await expectReady(page);
  const owner = shareButton(page, 'jc-reed');
  const panel = page.getByRole('dialog', { name: 'J. C. Reed', exact: true });
  const disclosure = panel.getByText('How the graph worked this out', { exact: true });
  const command = panel.locator('[data-holdings-command]');
  const close = panel.getByRole('button', { name: 'Close path' });

  await expect(page.locator('[data-holdings-asof="1920-12-31"]')).toBeVisible();
  await owner.click();
  await disclosure.click();
  await expect(panel.getByText('Run the same query yourself', { exact: true })).toBeVisible();
  await expect(command).toBeVisible();
  expect(await command.textContent()).toBe(expected);

  await page.evaluate(() => {
    Object.defineProperty(navigator, 'clipboard', {
      value: { async writeText(text: string) { document.body.dataset.copiedCommand = text; } },
    });
  });
  await panel.getByRole('button', { name: 'Copy', exact: true }).click();
  await expect(page.locator('body')).toHaveAttribute('data-copied-command', expected);

  await close.click();
  await page.getByRole('button', { name: 'Previous death', exact: true }).click();
  await expect(page.locator('[data-holdings-asof="1899-12-31"]')).toBeVisible();
  await owner.click();
  await disclosure.click();
  await expect(command).toBeVisible();
  expect(await command.textContent()).toBe(expected.replace('as_of="1920-12-31"', 'as_of="1899-12-31"'));

  await close.click();
  await page.getByRole('button', { name: 'Add a late heir', exact: true }).click();
  await page.getByRole('dialog', { name: 'Add a late heir' }).getByRole('button', { name: 'Yes', exact: true }).click();
  await expect(page.getByRole('button', { name: 'Late heir added', exact: true })).toBeVisible();
  await owner.click();
  await disclosure.click();
  await expect(command).toHaveCount(0);

  // The README line reads data/every-heir.rl, which holds Reed v. Norman only.
  await page.goto('./#/?family=roach-v-roach');
  await expectReady(page);
  await page.locator('.land-owners [data-owner]').first().getByRole('button').click();
  await page.getByRole('dialog').getByText('How the graph worked this out', { exact: true }).click();
  await expect(page.getByRole('dialog').getByText('Owner in the result:', { exact: false })).toBeVisible();
  await expect(page.locator('[data-holdings-command]')).toHaveCount(0);
});

// From a path, the query that worked it out runs again in Ask the graph, for the same date, with
// the owner in its result.
test('a path opens its query in Ask the graph, run for the same date', async ({ page }, testInfo) => {
  await page.goto('./#/owner/jc-reed?asof=1919-12-31');
  await expectReady(page);
  const panel = page.locator('[data-share-path]');
  await panel.getByText('How the graph worked this out', { exact: true }).click();
  await panel.getByRole('link', { name: 'Run it in Ask the graph', exact: true }).click();
  await expect(page).toHaveURL(/#\/judge\?family=reed-v-norman&asof=1919-12-31&section=ask$/);
  const ask = page.getByRole('region', { name: 'Ask the graph', exact: true });
  const heading = ask.getByRole('heading', { name: 'Ask the graph', exact: true });
  await expect(heading).toBeFocused();
  await expect(heading).toBeInViewport();
  await expect(ask.getByLabel('$as_of', { exact: true })).toHaveValue('1919-12-31');
  await expect(ask.getByRole('region', { name: 'Results', exact: true }).getByRole('row')
    .filter({ hasText: 'J. C. Reed' })).toHaveCount(1);
  await expectAccessibleFromTop(page, testInfo);
});

// The link carries the date and, from another court family, the family, so it runs the same query
// when opened in a new tab.
test('a path\'s Ask the graph link runs the same query in a new tab, for its own family', async ({ page }) => {
  await page.goto('./#/judge?asof=1919-12-31&section=ask');
  await expectReady(page);
  const ask = page.getByRole('region', { name: 'Ask the graph', exact: true });
  await expect(ask.getByLabel('$as_of', { exact: true })).toHaveValue('1919-12-31');
  await expect(ask.getByRole('region', { name: 'Results', exact: true }).getByRole('row')
    .filter({ hasText: 'J. C. Reed' })).toHaveCount(1);

  // The slider's first stop, the day before the earliest death, opens too.
  await page.goto('./#/judge?family=reed-v-norman&asof=1897-12-31&section=ask');
  await expect(ask.getByLabel('$as_of', { exact: true })).toHaveValue('1897-12-31');
  await expect(ask.getByRole('region', { name: 'Results', exact: true }).getByRole('row')
    .filter({ hasText: 'J. J. Reed' })).toHaveCount(1);
  // Its person links keep that date, so J. J. Reed opens holding his share.
  await expect(ask.getByRole('link', { name: 'jj-reed', exact: true })).toHaveAttribute('href', '#/owner/jj-reed?asof=1897-12-31');

  await page.goto('./#/owner/gigger-son?family=gigger-v-white&asof=1989-06-01');
  await expectReady(page);
  const panel = page.locator('[data-share-path]');
  await panel.getByText('How the graph worked this out', { exact: true }).click();
  const link = panel.getByRole('link', { name: 'Run it in Ask the graph', exact: true });
  await expect(link).toHaveAttribute('href', '#/judge?family=gigger-v-white&asof=1989-06-01&section=ask');
  const fresh = await page.context().newPage();
  await fresh.goto(`./${await link.getAttribute('href')}`);
  await expectReady(fresh);
  const freshAsk = fresh.getByRole('region', { name: 'Ask the graph', exact: true });
  await expect(freshAsk.getByLabel('$as_of', { exact: true })).toHaveValue('1989-06-01');
  const rows = freshAsk.getByRole('region', { name: 'Results', exact: true }).getByRole('row');
  await expect(rows.filter({ hasText: 'a son of the decedent (appellant)' })).toHaveCount(1);
  await expect(rows.filter({ hasText: 'J. C. Reed' })).toHaveCount(0);
  await fresh.close();

  // Back to Reed's link after switching to Gigger reads Reed again: the link names its family.
  await page.goto('./#/owner/jc-reed?asof=1919-12-31');
  await expectReady(page);
  await panel.getByText('How the graph worked this out', { exact: true }).click();
  await panel.getByRole('link', { name: 'Run it in Ask the graph', exact: true }).click();
  await page.evaluate(() => { location.hash = '#/?family=gigger-v-white'; });
  await expect(page.getByRole('heading', { level: 1 })).not.toHaveText('8 owners. Smallest share 1/40.');
  await page.goBack();
  await expect(page).toHaveURL(/#\/judge\?family=reed-v-norman&asof=1919-12-31&section=ask$/);
  await expect(ask.getByRole('region', { name: 'Results', exact: true }).getByRole('row')
    .filter({ hasText: 'J. C. Reed' })).toHaveCount(1);
});

test('the share diamond draws J. C. Reed\'s two lines meeting at him', async ({ page }, testInfo) => {
  await page.goto('./#/owner/jc-reed?asof=1920-12-31');
  await expectReady(page);
  const panel = page.locator('[data-share-path]');
  const diamond = panel.locator('svg[data-share-diamond]');
  await expect(diamond).toBeVisible();
  // Decorative: the lines and the sum below are what a screen reader reads.
  await expect(diamond).toHaveAttribute('aria-hidden', 'true');
  const holding = holdings.find(({ owner }) => owner === 'jc-reed')!;
  await expect(diamond.locator('[data-diamond-node="jc-reed"]')).toHaveText(`${names.get('jc-reed')} ${holding.num}/${holding.den}`);
  expect(await diamond.locator('[data-diamond-node]').evaluateAll((nodes) => nodes.map((node) => node.getAttribute('data-diamond-node')).sort()))
    .toEqual(['jc-reed', 'jj-reed', 'rachel-norman-reed', 'tract']);
  const edges = diamond.locator('[data-diamond-edge]');
  expect(await edges.evaluateAll((list) => list.map((edge) => `${edge.getAttribute('data-diamond-edge')} ${edge.textContent}`).sort()))
    .toEqual(['held jj-reed HELD 1/1', 'jj-reed jc-reed 1/2', 'jj-reed rachel-norman-reed 1/2', 'rachel-norman-reed jc-reed 1/4']);
  // Two lines meet at him, and the drawing sits above the lines and fits the panel.
  await expect(diamond.locator('[data-diamond-edge$=" jc-reed"]')).toHaveCount(2);
  const [drawing, firstLine, box] = await Promise.all([diamond.boundingBox(), panel.locator('.path-line').first().boundingBox(),
    panel.boundingBox()]);
  // Within 1 px: layout rounds edges to subpixels (0.25 px seen in Firefox), and a real overlap is many.
  expect(drawing!.y + drawing!.height).toBeLessThanOrEqual(firstLine!.y + 1);
  expect(drawing!.x + drawing!.width).toBeLessThanOrEqual(box!.x + box!.width + 1);
  expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBe(0);
  // Each name and share fits inside its box as rendered.
  expect(await diamond.evaluate((svg) => [...svg.querySelectorAll('g')].flatMap((group) => {
    const rect = group.querySelector('rect')!.getBBox();
    return [...group.querySelectorAll('text')].filter((text) => {
      const box = text.getBBox();
      return box.x < rect.x - 0.5 || box.x + box.width > rect.x + rect.width + 0.5;
    }).map((text) => text.textContent);
  }))).toEqual([]);
  // On a phone the path is a dialog with its own scroll: nothing in it scrolls sideways either.
  expect(await panel.evaluate((dialog) => dialog.scrollWidth - dialog.clientWidth)).toBe(0);
  await settleScroll(page);
  await page.evaluate(() => window.scrollTo(0, 0));
  await expectAccessible(page, testInfo);
});

// Counts, in a part of the page as drawn, the path band's lime (--lime) and the bold line's green
// (--green), allowing for antialiasing. The screenshot is read back through a canvas in the page.
async function pathColors(page: Page, clip: { x: number; y: number; width: number; height: number }) {
  const png = await page.screenshot({ clip });
  return page.evaluate(async (base64) => {
    const bytes = Uint8Array.from(atob(base64), (char) => char.charCodeAt(0));
    const bitmap = await createImageBitmap(new Blob([bytes], { type: 'image/png' }));
    const canvas = document.createElement('canvas');
    canvas.width = bitmap.width;
    canvas.height = bitmap.height;
    const context = canvas.getContext('2d')!;
    context.drawImage(bitmap, 0, 0);
    const { data } = context.getImageData(0, 0, canvas.width, canvas.height);
    let lime = 0;
    let green = 0;
    for (let i = 0; i < data.length; i += 4) {
      const [r, g, b] = [data[i], data[i + 1], data[i + 2]];
      if (g > 200 && r < 180 && b < 120) lime++;
      if (g < 120 && g - r > 30 && g - b > 20) green++;
    }
    return { lime, green };
  }, png.toString('base64'));
}

// J. C. Reed's band and bold lines run along the gap under J. J. Reed's and Rachel Norman Reed's
// cards, where her What if? and their + hang. They stop at each control and carry on past it, so
// no label reads as struck out, and the chart's thin line still shows through the clear control.
test("a chosen owner's path runs behind the + and What if? buttons, never through their words", async ({ page, viewport }) => {
  test.skip(!viewport || viewport.width < 900, 'The family chart draws its lines on a desktop only');
  // Still, so the band is drawn in full when the page is read.
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.goto('./');
  await expectReady(page);
  const family = page.getByRole('region', { name: 'Family' });
  await family.getByRole('button', { name: /J\. C\. Reed/ }).click();
  await expect(family.locator('.family-passed > polyline')).toHaveCount(3);
  await settleScroll(page);
  const controls = family.locator('.family-chart :is([data-what-if], [data-add-heir])');
  await expect(controls).toHaveCount(4);
  const whatIf = family.locator('.family-chart [data-what-if="rachel-norman-reed"]');
  const plus = family.locator('.family-chart [data-add-heir="rachel-norman-reed"]');

  // By the boxes: the band and every bold line take a mask that cuts out a box around each control,
  // and each control's own box sits inside one, on top of the lines where a click lands on it.
  const drawn = await family.locator('svg.family-edges').evaluate((svg: SVGSVGElement) => {
    const mask = svg.querySelector('mask')!;
    const ctm = svg.getScreenCTM()!;
    const knockouts = [...mask.querySelectorAll('rect[data-knockout]')].map((rect) => {
      const [x, y, width, height] = ['x', 'y', 'width', 'height'].map((name) => Number(rect.getAttribute(name)));
      const start = new DOMPoint(x, y).matrixTransform(ctm);
      const end = new DOMPoint(x + width, y + height).matrixTransform(ctm);
      return { left: start.x, top: start.y, right: end.x, bottom: end.y };
    });
    const crossed = [...document.querySelectorAll('.family-chart :is([data-what-if], [data-add-heir])')].flatMap((control) => {
      const box = control.getBoundingClientRect();
      const inside = knockouts.some(({ left, top, right, bottom }) => left <= box.left + 0.5 && top <= box.top + 0.5
        && right >= box.right - 0.5 && bottom >= box.bottom - 0.5);
      const hit = document.elementFromPoint(box.left + box.width / 2, box.top + box.height / 2)?.closest('button');
      return inside && hit === control ? [] : [control.getAttribute('aria-label')];
    });
    return {
      mask: `url(#${mask.id})`,
      masked: [...svg.querySelectorAll('.family-passed, .line-active')].map((element) => element.getAttribute('mask')),
      knockouts: knockouts.length,
      crossed,
    };
  });
  expect(drawn.masked.length).toBeGreaterThan(1);
  expect(new Set(drawn.masked)).toEqual(new Set([drawn.mask]));
  expect(drawn.knockouts).toBe(4);
  expect(drawn.crossed).toEqual([]);

  // As drawn: no lime band and no bold green inside any control, and the band still runs on both
  // sides of the What if?: down past J. J. Reed's +, and on towards Rachel Norman Reed's +.
  for (const control of await controls.all()) {
    expect(await pathColors(page, (await control.boundingBox())!), await control.getAttribute('aria-label') ?? '')
      .toEqual({ lime: 0, green: 0 });
  }
  const [what, add] = await Promise.all([whatIf.boundingBox(), plus.boundingBox()]);
  const before = { x: what!.x - 10, y: what!.y, width: 8, height: what!.height };
  const after = { x: what!.x + what!.width + 4, y: what!.y, width: add!.x - (what!.x + what!.width) - 8, height: what!.height };
  expect((await pathColors(page, before)).lime).toBeGreaterThan(0);
  expect((await pathColors(page, after)).lime).toBeGreaterThan(0);

  // Both still read in full and take a click.
  await expect(whatIf).toHaveText('What if?');
  expect(await whatIf.evaluate((button) => button.scrollWidth - button.clientWidth)).toBeLessThanOrEqual(0);
  await whatIf.click({ trial: true });
  await plus.click({ trial: true });
});

// The query behind the share sits right under its sum, ahead of the drawing and the lines. Only
// the order changed: the panel keeps the owner list's width, and a phone's sheet fits 390 px.
test('the query that worked out a share sits right under its sum', async ({ page, viewport }) => {
  await page.goto('./#/?asof=1920-12-31');
  await expectReady(page);
  await expect(page.locator('[data-holdings-asof="1920-12-31"]')).toBeVisible();
  const closedWidth = (await page.locator('.land-rail').boundingBox())!.width;
  await shareButton(page, 'jc-reed').click();
  const panel = page.getByRole('dialog', { name: 'J. C. Reed', exact: true });
  const sum = panel.locator('[data-path-sum]');
  await expect(sum).toHaveText('1/2 + 1/8 = 5/8');
  const disclosure = panel.locator('details.path-query');
  await expect(disclosure).toHaveCount(1);
  await expect(disclosure.locator(':scope > summary')).toHaveText('How the graph worked this out');
  await expect(disclosure).toHaveJSProperty('open', false);
  expect(await sum.evaluate((element) => element.nextElementSibling?.matches('details.path-query') ?? false)).toBe(true);
  // Measured once the panel has settled: read during its opening, the boxes can still be moving.
  const order = async () => {
    const [sumBox, queryBox, drawingBox, lineBox] = await Promise.all([sum.boundingBox(), disclosure.boundingBox(),
      panel.locator('svg[data-share-diamond]').boundingBox(), panel.locator('.path-line').first().boundingBox()]);
    return queryBox!.y >= sumBox!.y + sumBox!.height && queryBox!.y + queryBox!.height <= drawingBox!.y
      && queryBox!.y + queryBox!.height <= lineBox!.y;
  };
  await expect.poll(order).toBe(true);
  await disclosure.locator(':scope > summary').click();
  await expect(disclosure.locator('[data-holdings-match]')).toBeVisible();
  await expect(disclosure.getByRole('link', { name: 'Run it in Ask the graph', exact: true })).toBeVisible();

  // On a desktop the panel is as wide as the owner list's column was, as before the move.
  if (viewport && viewport.width >= 900) expect(Math.abs((await panel.boundingBox())!.width - closedWidth)).toBeLessThanOrEqual(1);
  // Nothing scrolls sideways, the open query included: the page, or a phone's sheet at 390 px.
  expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBe(0);
  expect(await panel.evaluate((dialog) => dialog.scrollWidth - dialog.clientWidth)).toBe(0);
});

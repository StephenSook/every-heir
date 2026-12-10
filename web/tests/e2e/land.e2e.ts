import { execFileSync } from 'node:child_process';
import { readFileSync } from 'node:fs';
import { expect, test } from '@playwright/test';
import { parseShare } from '../../src/engine/rational';
import { dateText } from '../../src/ui/answer';
import { landContext } from '../../src/ui/land-context';
import { expectedHoldings, parseExport, type BuildReceipt } from '../../src/engine/verify';
import { expectAccessible, expectAccessibleFromTop, expectReady } from './privacy';
import { expectFoldedCode } from './refusal-codes';

const reed = parseExport(readFileSync(new URL('../../../data/export/reed-v-norman.json', import.meta.url), 'utf8'));
const dates = Object.keys(reed.expected).sort();
const first = Number(dates[0].slice(0, 4));
const last = Number(dates.at(-1)!.slice(0, 4));

test('court_family_param_opens_each_export', async ({ page }) => {
  test.slow();
  const dist = new URL('../../dist/', import.meta.url);
  const receipt = JSON.parse(readFileSync(new URL('build.json', dist), 'utf8')) as BuildReceipt;
  const catalogue = JSON.parse(readFileSync(new URL('../../../docs/refusals.json', import.meta.url), 'utf8')) as {
    refusals: { code: string; reason: string; fix: string }[];
  };
  const reasons = new Map(catalogue.refusals.map(({ code, reason }) => [code, reason]));
  const fixes = new Map(catalogue.refusals.map(({ code, fix }) => [code, fix]));
  const paths = Object.keys(receipt.exports);
  expect(paths).toHaveLength(9);
  const withoutSettledDeaths: string[] = [];
  const errors: string[] = [];
  page.on('pageerror', (error) => errors.push(error.message));
  page.on('console', (message) => {
    if (message.type() === 'error') errors.push(message.text());
  });

  for (const path of paths) {
    const id = path.slice('exports/'.length, -'.json'.length);
    await test.step(id, async () => {
      const family = parseExport(readFileSync(new URL(path, dist), 'utf8'));
      const latest = Object.keys(family.expected).sort().at(-1);
      if (!latest) withoutSettledDeaths.push(id);
      await page.goto(`./#/?family=${id}`);
      await expect(page.locator('#land').getByText(family.title, { exact: true })).toBeVisible();
      await expectReady(page);
      const rows = latest ? expectedHoldings(family, latest) : family.facts.held.map(parseShare);
      const smallest = rows.reduce((a, b) => a.num * b.den <= b.num * a.den ? a : b);
      const owners = rows.length === 1 ? '1 owner' : `${rows.length} owners`;
      // A family none of whose deaths is worked out never counts its first holders as an answer.
      await expect(page.getByRole('heading', { level: 1 }))
        .toHaveText(latest ? `${owners}. Smallest share ${smallest.num}/${smallest.den}.` : 'Shares are not worked out.');
      const bar = page.locator('.land-stage .land-strip');
      const signatureOpener = page.locator('.signature-opener, .signatures > summary');
      const context = page.locator('.land-case > .land-context');
      await expect(context).toBeVisible();
      // About the case, from its record, and the same on every date.
      await expect(context).toHaveText(landContext(family.facts));
      expect(await context.evaluate((element) => element.scrollWidth <= element.clientWidth)).toBe(true);
      await expect(bar).toBeVisible();
      await expect(page.locator('.family button[data-person]').first()).toBeVisible();
      await expect(page.getByRole('button', { name: 'Edit family', exact: true })).toBeVisible();
      await expect(page.getByRole('button', { name: 'Add a late heir', exact: true })).toHaveCount(id === 'reed-v-norman' ? 1 : 0);
      await expect(page.locator('.land-rail a', { hasText: 'Print worksheet' }))
        .toHaveAttribute('href', id === 'reed-v-norman' ? '#/worksheet' : `#/worksheet?family=${id}`);
      await expect(page.getByRole('slider', { name: 'Year' })).toHaveCount(latest ? 1 : 0);
      if (!latest) {
        await expect(bar).toContainText('The split is not worked out.');
        for (const { person } of family.facts.held) {
          await expect(bar).toContainText(family.facts.people.find(({ id }) => id === person)!.name);
        }
        await expect(bar.locator('[data-segment]')).toHaveCount(0);
        await expect(signatureOpener).toHaveCount(0);
        await expect(page.getByRole('button', { name: /^Replay/ })).toHaveCount(0);
        await expect(page.locator('.asof-note-slot')).toHaveCount(0);
        await expect(page.locator('time')).toHaveCount(0);
      } else {
        await expect(bar.locator('[data-segment="owner"]').first()).toBeVisible();
        await expect(signatureOpener).toHaveText(`Whose signature (${rows.length})`);
      }
      // The refused death to_settle records takes the engine's own messages, which name its people: one
      // message as one line, and several that say the same thing about different people as one sentence
      // naming them all. Others, the catalogue.
      const recorded = family.to_settle;
      const messagesFor = (person: string, code: string) => recorded?.death === person
        ? recorded.messages.filter((_, index) => recorded.codes[index] === code) : [];
      // A role the record names someone by (a lowercase start or a closing parenthesis) takes "The
      // death of", where "'s" would land on the parenthesis.
      const deathOf = (person: string) => {
        const name = family.facts.people.find(({ id }) => id === person)!.name;
        return /^[a-z]|\)$/.test(name) ? `The death of ${name}` : `${name}'s death`;
      };
      const refusalLines = family.deaths.filter(({ settled }) => !settled).flatMap(({ person, codes }) =>
        [...new Set(codes)].flatMap((code) => {
          expect(reasons.has(code), code).toBe(true);
          const said = messagesFor(person, code);
          if (said.length > 1) return [];
          return [`${deathOf(person)} is not worked out: ${said.length ? `${said[0]}.` : reasons.get(code)}`];
        }));
      for (const { person, codes } of family.deaths.filter(({ settled }) => !settled)) {
        for (const code of new Set(codes)) {
          const said = messagesFor(person, code);
          if (said.length < 2) continue;
          const card = page.locator(`[data-stopped-death="${person}"]`);
          // Bell's five children and Hughes's three each share one reason (stop-card.e2e.ts reads it whole).
          const reason = card.locator('.land-stop-reason > p').first();
          const start = `${deathOf(person)} is not worked out. For each of these ${said.length} people, `;
          await expect.poll(async () => (await reason.textContent())?.startsWith(start)).toBe(true);
          for (const message of said) await expect(reason).toContainText(/whether (.+) outlived /.exec(message)![1]);
          await expect(card.locator('.land-stop-messages li')).toHaveCount(0);
        }
      }
      // The record's own lines. A both-ways branch under a stop card says which later deaths its
      // answer leaves open (Payton's: Rena Payton's), and those are the branch's, not the record's.
      await expect.poll(() => page.getByText(/ is not worked out: /).evaluateAll((nodes) => nodes
        .filter((node) => !node.closest('.both-ways'))
        .map((node) => (node.textContent ?? '').replace(/\s+/g, ' ').trim()))).toEqual(refusalLines);
      // Each stopped death is one stop card: every code with its fix, the export's own for the death
      // to_settle records (Jones's husband's election), the catalogue's otherwise.
      const stopped = family.deaths.filter(({ settled }) => !settled);
      await expect(page.locator('[data-stopped-death]')).toHaveCount(stopped.length);
      for (const { person, codes } of stopped) {
        const card = page.locator(`[data-stopped-death="${person}"]`);
        // The card's own codes: a both-ways branch inside it can show a later death's.
        await expect(card.locator('code:not(.both-ways code)')).toHaveText([...new Set(codes)]);
        // Each fix in its own code's reason block, in the codes' order.
        for (const [index, code] of [...new Set(codes)].entries()) {
          const own = recorded?.death === person ? recorded.fixes[recorded.codes.indexOf(code)] : undefined;
          await expect(card.locator('.land-stop-reason').nth(index)).toContainText(own ?? fixes.get(code)!);
        }
      }
      expect(errors).toEqual([]);
    });
  }
  // The families whose exports settle no death. Gigger v. White settles one under the eras rule
  // book (PR #25), so it left this list.
  expect(withoutSettledDeaths.sort()).toEqual([
    'bell-v-carter', 'brittain-bros-v-davis', 'hughes-v-heard', 'payton-v-johnson',
  ]);
});

test('court_family_and_asof_params_work_together', async ({ page }) => {
  await page.goto('./#/?family=roach-v-roach&asof=1997-12-31');
  await expectReady(page);
  await expect(page.locator('#land').getByText('Roach v. Roach (Ga. 2009)', { exact: true })).toBeVisible();
  await expect(page.locator('.land-owners')).toHaveAttribute('data-holdings-asof', '1997-12-31');
  // The address names a date, so the land names it, though the replay's start is the same day.
  await expect(page.locator('.land-case time')).toHaveAttribute('datetime', '1997-12-31');
  await expect(page.locator('.land-context')).toHaveText('A son of Joseph S. Roach, Sr. (the 1998 decedent) died on September 13, 1998.');
});

// Its own test: axe's injected stylesheet is a CSP error in WebKit's console, which the test above
// counts as a failure.
test('a_refused_court_family_shows_an_accessible_stop_card', async ({ page }, testInfo) => {
  await page.goto('./#/?family=brittain-bros-v-davis');
  await expectReady(page);
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Shares are not worked out.');
  await expect(page.locator('.land-context')).toHaveText('J. W. Davis died on February 24, 1920.');
  await expect(page.locator('[data-stopped-death]').first()).toBeVisible();
  await expectAccessible(page, testInfo);
});

test('bell_shows_the_original_holding_without_owners_or_signers', async ({ page }) => {
  await page.goto('./#/?family=bell-v-carter');
  await expectReady(page);
  const bar = page.locator('.land-stage .land-strip');
  await expect(bar.getByText('Mary A. Carter held the land. The split is not worked out.', { exact: true })).toBeVisible();
  await expect(bar).toHaveCSS('border-top-style', 'dashed');
  await expect(page.locator('.land-stage')).not.toHaveAttribute('aria-hidden', 'true');
  await expect(page.locator('.land-owners, .signature-opener, .signatures, .family-share')).toHaveCount(0);
});

// On a narrow phone the longest stopped line wraps, so the bar scrolls with the page there instead
// of sticking over the controls under it.
test('a stopped family bar does not stick over the page on a narrow phone', async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 700 });
  await page.goto('./#/?family=payton-v-johnson');
  await expectReady(page);
  const stage = page.locator('.land-stage');
  await expect(stage.locator('.land-strip-stopped')).toContainText('The split is not worked out.');
  await expect(stage).toHaveCSS('position', 'static');
  // Reed's bar still sticks, so the owners stay in view.
  await page.goto('about:blank');
  await page.goto('./#/');
  await expectReady(page);
  await expect(page.locator('.land-stage')).toHaveCSS('position', 'sticky');
});

test('unknown_court_family_stops_before_loading_the_engine', async ({ page }, testInfo) => {
  const requests: string[] = [];
  const errors: string[] = [];
  page.on('request', (request) => requests.push(new URL(request.url()).pathname));
  page.on('pageerror', (error) => errors.push(error.message));
  await page.goto('./#/?family=not-a-court-family');
  await expect(page.getByText('No court family named not-a-court-family.', { exact: true })).toBeVisible();
  const back = page.getByRole('link', { name: 'Back to Reed' });
  await expect(back).toHaveAttribute('href', '#/');
  await expect(page.locator('.land-stage')).toHaveCount(0);
  // It lists the nine court families, each a link to its land with its verdict, and keeps the menu.
  await expect(page.getByRole('heading', { level: 1 })).toBeFocused();
  const links = page.locator('.unknown-families a');
  await expect(links).toHaveCount(9);
  await expect(links.filter({ hasText: 'Bell v. Carter' })).toHaveAttribute('href', '#/?family=bell-v-carter');
  await expect(links.filter({ hasText: 'Reed v. Norman' })).toHaveAttribute('href', '#/');
  await expect(page.getByRole('banner').getByRole('button', { name: 'Menu', exact: true })).toHaveCount(1);
  await expectAccessible(page, testInfo);
  expect(requests.filter((path) => /\/exports\/|relate\.worker-|\.wasm$/.test(path))).toEqual([]);
  expect(page.workers()).toHaveLength(0);
  expect(errors).toEqual([]);
  await back.click();
  await expectReady(page);
  await expect(page.locator('#land').getByText(reed.title, { exact: true })).toBeVisible();
});

test('land_labels_and_share_swatches_match_the_bar', async ({ page }) => {
  await page.goto('./');
  await expectReady(page);
  await expect(page.locator('.signature-opener, .signatures > summary')).toHaveText('Whose signature (8)');
  await expect(page.locator('.land-owners')).toHaveAttribute('data-holdings-asof', dates.at(-1)!);
  const rail = page.locator('.land-labels');
  await expect(rail).toHaveAttribute('aria-hidden', 'true');
  await expect(rail.getByText('J. C. Reed 5/8', { exact: true })).toBeVisible();
  await expect(rail.getByText('5 × 1/40', { exact: true })).toBeVisible();

  const expected = reed.expected[dates.at(-1)!];
  const segments = await page.locator('.land-stage .land-strip > span').evaluateAll((pieces) => pieces.map((piece) => ({
    owners: JSON.parse(piece.getAttribute('data-segment-owners') ?? '[]') as string[],
    pattern: piece.getAttribute('data-pattern'),
  })));
  expect(segments.flatMap(({ owners }) => owners).sort()).toEqual(expected.map(({ owner }) => owner).sort());
  for (const { owner } of expected) {
    const pattern = segments.find(({ owners }) => owners.includes(owner))?.pattern;
    expect(pattern).toMatch(/^(0|1|2|tail)$/);
    const row = page.locator(`.land-owners [data-owner="${owner}"] button`);
    const card = page.locator(`.family button[data-person="${owner}"]`);
    for (const button of [row, card]) {
      const swatch = button.locator('.land-swatch');
      await expect(swatch).toBeVisible();
      await expect(swatch).toHaveAttribute('aria-hidden', 'true');
      await expect(swatch).toHaveAttribute('data-pattern', pattern!);
    }
  }
});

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

test('timeline_names_each_death_under_its_year', async ({ page }) => {
  await page.goto('./');
  await expectReady(page);
  const timeline = page.locator('.date-track');
  const slider = page.getByRole('slider', { name: 'Year' });
  const readout = timeline.locator('label strong');
  await expect(slider).toHaveValue(String(last));
  await expect(readout).toBeVisible();
  await expect(readout).toHaveText(String(last));
  await expect(readout).toHaveAttribute('aria-hidden', 'true');

  const settled = new Set(reed.deaths.filter(({ settled }) => settled).map(({ person }) => person));
  const people = reed.facts.people.filter(({ id, died_to }) => settled.has(id) && died_to)
    .sort((a, b) => a.died_to!.localeCompare(b.died_to!));
  const years = await timeline.locator('datalist option').evaluateAll((options) =>
    options.map((option) => Number((option as HTMLOptionElement).value)));
  expect(years).toEqual([...new Set(people.map(({ died_to }) => Number(died_to!.slice(0, 4))))]);
  await expect(timeline.locator('.date-ticks')).toHaveAttribute('aria-hidden', 'true');
  await expect(timeline.locator('.date-tick-label')).toHaveCount(years.length);

  for (const year of years) {
    const names = people.filter(({ died_to }) => died_to!.slice(0, 4) === String(year)).map(({ name }) => name);
    const label = timeline.locator(`[data-tick-year="${year}"] .date-tick-label`);
    await expect(label).toHaveCount(1);
    await expect(label).toBeVisible();
    await expect(label).toHaveText(`${year} ${names.join(' and ')}`);
  }

  await page.evaluate(() => document.fonts.ready.then(() => undefined));
  await slider.focus();
  await slider.press('Home');
  const step = Number(await slider.getAttribute('step'));
  expect(step).toBe(1);
  let current = Number(await slider.getAttribute('min'));
  await expect(slider).toHaveValue(String(current));
  for (const year of years) {
    while (current < year) {
      await slider.press('ArrowRight');
      current += step;
      await expect(slider).toHaveValue(String(current));
    }
    await expect(slider).toHaveValue(String(year));
    await expect(readout).toHaveText(String(year));
    await expect(slider).toBeFocused();
    const { thumb, anchor, inputBox, outline, outlineOffset, outlineStyle, readoutBox, labels } =
      await timeline.evaluate((track, year) => {
        const input = track.querySelector('input')!;
        const inputBox = input.getBoundingClientRect().toJSON() as DOMRect;
        const style = getComputedStyle(input);
        const thumbWidth = parseFloat(style.getPropertyValue('--date-thumb-size'));
        const progress = (input.valueAsNumber - Number(input.min)) / (Number(input.max) - Number(input.min));
        const thumb = inputBox.left + progress * (inputBox.width - thumbWidth) + thumbWidth / 2;
        const outlineOffset = parseFloat(style.outlineOffset);
        const outset = outlineOffset + parseFloat(style.outlineWidth);
        const anchor = track.querySelector(`[data-tick-year="${year}"] .date-tick-anchor`)!.getBoundingClientRect();
        return {
          thumb, anchor: (anchor.left + anchor.right) / 2, inputBox, outlineOffset, outlineStyle: style.outlineStyle,
          outline: {
            left: inputBox.left - outset, right: inputBox.right + outset,
            top: inputBox.top - outset, bottom: inputBox.bottom + outset,
          },
          readoutBox: track.querySelector('label strong')!.getBoundingClientRect().toJSON() as DOMRect,
          labels: [...track.querySelectorAll('.date-tick-label')].map((label) =>
            label.getBoundingClientRect().toJSON() as DOMRect),
        };
      }, year);
    const overlaps = (a: typeof outline, b: typeof outline) =>
      a.left < b.right && a.right > b.left && a.top < b.bottom && a.bottom > b.top;
    expect(Math.abs(thumb - anchor), `Death tick for ${year}`).toBeLessThanOrEqual(12);
    expect(outlineStyle).toBe('solid');
    expect(outlineOffset).toBeGreaterThanOrEqual(2);
    expect(overlaps(outline, readoutBox)).toBe(false);
    for (const [index, label] of labels.entries()) {
      // Within 1 px: layout rounds edges to subpixels, and a label over the track is off by many.
      expect(label.top).toBeGreaterThanOrEqual(inputBox.bottom - 1);
      expect(label.left).toBeGreaterThanOrEqual(inputBox.left - 1);
      expect(label.right).toBeLessThanOrEqual(inputBox.right + 1);
      expect(overlaps(outline, label)).toBe(false);
      for (const other of labels.slice(index + 1)) expect(overlaps(label, other)).toBe(false);
    }
  }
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
    // The slider's first year is the start, before any recorded death, so December 31 of that
    // year is asked for by address, as a reader would link it.
    if (year === first - 1) await page.evaluate((stamp) => { location.hash = `#/?asof=${stamp}`; }, date);
    else for (let i = 0; i < Math.abs(year - current); i++) await slider.press(forward ? 'ArrowRight' : 'ArrowLeft');
    const list = page.locator(`[data-holdings-asof="${date}"]`);
    await expect(list).toBeVisible();
    const code = page.getByText('as_of_unclear', { exact: true });
    // The engine refuses an unclear date.
    if (expected[date].unclear.length) {
      await expectFoldedCode(list, 'as_of_unclear');
      for (const name of expected[date].unclear) {
        const person = reed.facts.people.find((entry) => entry.name === name)!;
        const range = `between ${dateText(person.died_from!)} and ${dateText(person.died_to!)}`;
        await expect(list.getByText(`${name} died ${range}.`, { exact: true })).toBeVisible();
      }
      await expect(list.locator('[data-owner]')).toHaveCount(0);
      continue;
    }
    const actual = await list.locator('[data-owner]').evaluateAll((rows) => rows.map((row) => {
      const { owner, num, den, paths } = (row as HTMLElement).dataset;
      return [owner, num, den, paths];
    }));
    expect(actual.sort()).toEqual(expected[date].rows.sort());
    for (const row of expected[date].rows) {
      await expect(list.locator(`[data-owner="${row[0]}"]`)).toContainText(`${row[1]}/${row[2]}`);
    }
    await expect(code).toHaveCount(0);
  }
  const share = page.locator('[data-owner="jc-reed"] button');
  await share.click();
  await expect(share).toHaveAttribute('aria-expanded', 'true');
  const citations = page.locator('[data-share-path]').getByRole('link', { name: /§ 2452\(4\)/ });
  await expect(citations).toHaveCount(2);
  for (const citation of await citations.all()) await expect(citation).toBeVisible();
  // Opening a court family's path may read the public statute source-page list, once per tab and
  // from this origin (source-pages.e2e covers it). Nothing else may be requested after ready.
  const sourcePages = await page.evaluate(() => new URL('source-pages.json', document.baseURI).href);
  expect(requests.slice(before).filter((url) => url !== sourcePages)).toEqual([]);
  // Opening the path scrolls the bar under the sticky header, smoothly. The axe check reads a
  // control the header half covers mid-scroll as too small, so it runs from the top of the page.
  // Chromium drops an instant scroll made while that smooth scroll runs (the next frame puts the
  // page back part-way down), so this waits until the page stays at the top.
  await expectAccessibleFromTop(page, testInfo);
});

test('a heading focused by the page shows no focus box', async ({ page }) => {
  // The page moves focus to the headline after a route change and after a replay, so a screen
  // reader announces it; the heading is not a control, so it draws no outline for anyone.
  await page.goto('./#/?asof=1920-12-31');
  await expectReady(page);
  const headline = page.locator('#land h1');
  await headline.focus();
  await expect(headline).toBeFocused();
  await expect(headline).toHaveCSS('outline-style', 'none');
  await page.getByRole('button', { name: /^Replay from/ }).click();
  await expect(page.locator('.land-owners')).toHaveAttribute('data-holdings-asof', '1920-12-31', { timeout: 30_000 });
  await headline.focus();
  await expect(headline).toHaveCSS('outline-style', 'none');
});

test('death_tick_marks_stand_clear_of_their_labels', async ({ page }) => {
  await page.goto('./');
  await expectReady(page);
  await page.evaluate(() => document.fonts.ready.then(() => undefined));
  const gaps = await page.locator('.date-ticks').evaluate((track) =>
    [...track.querySelectorAll('.date-tick')].map((tick) => {
      const anchor = tick.querySelector('.date-tick-anchor')!.getBoundingClientRect();
      const label = tick.querySelector('.date-tick-label')!;
      const range = document.createRange();
      range.selectNodeContents(label);
      // The text's own box, not the line box, so leading cannot hide a mark touching the letters.
      return { label: label.textContent, gap: range.getBoundingClientRect().top - anchor.bottom };
    }));
  expect(gaps.length).toBeGreaterThan(0);
  for (const { label, gap } of gaps) expect(gap, `${label}`).toBeGreaterThanOrEqual(3);
});

test('owners_read_in_one_order_everywhere', async ({ page }) => {
  await page.setViewportSize({ width: 1920, height: 1080 });
  await page.goto('./');
  await expectReady(page);
  const owners = page.locator('.land-owners .land-owner-name');
  await expect(owners).toHaveCount(reed.expected[dates.at(-1)!].length);
  const names = await owners.allTextContents();
  const label = `Whose signature (${names.length})`;
  const summary = page.locator('.signatures > summary');
  await expect(summary.locator('h2')).toHaveText(label);
  await summary.click();
  const signatures = page.getByRole('table', { name: `Owners on December 31, ${last}` });
  await expect(signatures.getByRole('rowheader')).toHaveText(names);

  await page.locator('.signatures').getByRole('link', { name: 'Print worksheet', exact: true }).click();
  await expect(page).toHaveURL(/#\/worksheet$/);
  const shares = page.getByRole('table', { name: 'Owner shares' });
  await expect(shares.getByRole('rowheader')).toHaveText(names);
  const sections = page.locator('[data-worksheet-owner]').getByRole('heading', { level: 2 });
  await expect(sections).toHaveCount(names.length);
  expect(await sections.evaluateAll((headings) => headings.map((heading) =>
    Array.from(heading.childNodes)
      .filter((node) => node.nodeType === Node.TEXT_NODE)
      .map((node) => node.textContent).join('').trim(),
  ))).toEqual(names);

  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto('./');
  await expectReady(page);
  await expect(owners).toHaveCount(names.length);
  const opener = page.getByRole('button', { name: `Whose signature (${await owners.count()})`, exact: true });
  await opener.click();
  const dialog = page.getByRole('dialog', { name: /^Whose signature/ });
  await expect(dialog.getByRole('heading', { level: 2 })).toHaveText(label);
  await page.keyboard.press('Escape');
  await expect(opener).toBeFocused();

  // December 31, 1898 is inside J. J. Reed's death range, and the engine refuses an unclear date.
  await page.evaluate((date) => { location.hash = `#/?asof=${date}`; }, `${first - 1}-12-31`);
  const refusal = page.getByRole('alert').filter({ hasText: 'as_of_unclear' });
  await expect(refusal).toHaveAttribute('data-holdings-asof', `${first - 1}-12-31`);
  // No shares are known on that date, so the signature list gives no count.
  await expect(owners).toHaveCount(0);
  await expect(page.getByRole('button', { name: 'Whose signature', exact: true })).toBeVisible();
});

test('closing_the_signature_sheet_does_not_take_focus_back_later', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto('./');
  await expectReady(page);
  const owners = page.locator('.land-owners .land-owner-name');
  const opener = page.getByRole('button', { name: `Whose signature (${await owners.count()})`, exact: true });
  await opener.click();
  await expect(page.getByRole('dialog', { name: /^Whose signature/ })).toBeVisible();
  // Close the sheet and move focus in the same task, as a quick keyboard or switch user can,
  // then let two frames pass: focus must stay where it went.
  const focused = await page.evaluate(async () => {
    document.querySelector<HTMLButtonElement>('button[aria-label="Close signatures"]')!.click();
    document.querySelector<HTMLInputElement>('input[type="range"]')!.focus();
    await new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done)));
    return document.activeElement?.getAttribute('type');
  });
  expect(focused).toBe('range');
  const slider = page.getByRole('slider', { name: 'Year' });
  await slider.press('Home');
  await expect(slider).toHaveValue(await slider.getAttribute('min') ?? '');

  // Closing without moving focus still returns it to the button that opened the sheet (the earlier
  // date's shares are not known, so it has no count now).
  const earlierOpener = page.getByRole('button', { name: /^Whose signature( \(\d+\))?$/ });
  await earlierOpener.click();
  await page.keyboard.press('Escape');
  await expect(earlierOpener).toBeFocused();
});

test('signature_list_shows_its_limit_line', async ({ page, viewport }, testInfo) => {
  await page.goto('./');
  await expectReady(page);
  const slider = page.getByRole('slider', { name: 'Year' });
  await expect(slider).toHaveValue(String(last));
  await page.locator('.signature-opener, .signatures > summary', { hasText: /^Whose signature \(\d+\)$/ }).click();
  const signers = page.getByRole('table', { name: `Owners on December 31, ${last}` });
  await expect(signers.locator('tbody tr')).toHaveCount(reed.expected[dates.at(-1)!].length);
  await expect(signers.getByRole('rowheader', { name: 'J. C. Reed' })).toBeVisible();
  await expect(signers.getByText('1/40', { exact: true }).first()).toHaveCSS('white-space', 'nowrap');
  await expect(signers.getByText('Living on record').first()).toBeVisible();
  await expect(page.getByText('Owners under the facts entered here. A lawyer confirms who must sign.')).toBeVisible();
  await expectAccessible(page, testInfo);
  if (viewport && viewport.width <= 899) {
    const sheet = page.getByRole('dialog', { name: /^Whose signature \(\d+\)$/ });
    await expect(sheet).toBeVisible();
    await expect(sheet.getByRole('button', { name: 'Close signatures' })).toBeFocused();
    await page.keyboard.press('Escape');
    await expect(sheet).toBeHidden();
    await expect(page.getByRole('button', { name: /^Whose signature \(\d+\)$/ })).toBeFocused();
  }
});

test('the replay start is the original holding, before any recorded death, for every court family', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' });
  // Frady's first death is April 28, 1971: December 31, 1970 is before anything its file records.
  for (const [route, startYear, context] of [
    ['./', 1898, 'J. J. Reed died in 1898 or 1899 with no will.'],
    ['./#/?family=frady-v-irvin', 1970, 'The decedent (co-owner of the Bertie Green Place) and his widow held the land.'],
  ] as const) {
    await page.goto(route);
    await expectReady(page);
    await page.getByRole('button', { name: `Replay from ${startYear}`, exact: true }).click();
    await expect(page.locator('.land-case').getByText('Before any recorded death', { exact: true })).toBeVisible();
    await expect(page.locator('.land-case time')).toHaveCount(0);
    await expect(page.locator('.land-context')).toHaveText(context);
    await expect(page.getByRole('slider', { name: 'Year' })).toHaveValue(String(startYear));
    await expect(page.getByRole('list', { name: 'Original owners of the tract' })).toBeVisible();
    await expect(page.locator('.signature-table caption')).toHaveText('Original owners');
    // The next death still reads its own date.
    await page.getByRole('button', { name: 'Next death', exact: true }).click();
    await expect(page.locator('.land-case time')).toHaveCount(1);
    // The line is about the case, so the next date keeps it as it was.
    await expect(page.locator('.land-context')).toHaveText(context);
  }
});

test('the court chip sits on the date line on a desktop and on its own line under the answer on a phone', async ({ page, viewport }) => {
  await page.goto('./#/?asof=1920-12-31');
  await expectReady(page);
  await expect(page.locator('.land-context')).toHaveText('J. J. Reed died in 1898 or 1899 with no will.');
  // One copy shows at each width, so a screen reader meets one link.
  const chip = page.getByRole('link', { name: / · Sealed court check: / });
  await expect(chip).toHaveCount(1);
  await expect(chip).toBeVisible();
  const box = (await chip.boundingBox())!;
  const dateLine = (await page.locator('.land-case').boundingBox())!;
  const answer = (await page.locator('h1.land-answer').boundingBox())!;
  if ((viewport?.width ?? 0) >= 900) {
    // Within 1 px: layout rounds edges to subpixels, and a chip off its line is off by many.
    expect(box.y).toBeGreaterThanOrEqual(dateLine.y - 1);
    expect(box.y + box.height).toBeLessThanOrEqual(dateLine.y + dateLine.height + 1);
    expect(box.height).toBeGreaterThanOrEqual(24);
  } else {
    expect(box.y).toBeGreaterThanOrEqual(answer.y + answer.height - 1);
    expect(Math.round(box.height * 100) / 100).toBeGreaterThanOrEqual(44);
  }
});

// A family none of whose deaths could be worked out has no date to show: its date line names the
// death it stopped at, not "Before any recorded death" above that death's own date.
test('a stopped family names the death it stopped at', async ({ page }) => {
  for (const id of ['bell-v-carter', 'brittain-bros-v-davis', 'hughes-v-heard', 'payton-v-johnson']) {
    const family = parseExport(readFileSync(new URL(`../../../data/export/${id}.json`, import.meta.url), 'utf8'));
    const stop = family.deaths.find(({ settled, codes }) => !settled && codes[0] !== 'earlier_death_refused')!;
    const name = family.facts.people.find(({ id: person }) => person === stop.person)!.name;
    await page.goto('about:blank');
    await page.goto(`./#/?family=${id}`);
    await expectReady(page);
    const header = page.locator('.land-case');
    await expect(header.getByText(`Stopped at the death of ${name}`, { exact: true }), id).toBeVisible();
    await expect(header.getByText('Before any recorded death', { exact: true }), id).toHaveCount(0);
  }
});

// A family link that names no court family says so, and never opens Reed's land in its place.
test('an unknown family id says no court family has that name', async ({ page }) => {
  await page.goto('./#/?family=no-such-family');
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('No court family named no-such-family.');
  await expect(page.getByRole('link', { name: 'Back to Reed' })).toBeVisible();
  await expect(page.locator('.unknown-families li')).toHaveCount(9);
  await expect(page.locator('.land-owners')).toHaveCount(0);
});

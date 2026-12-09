import { execFileSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { readFileSync } from 'node:fs';
import { expect, test } from '@playwright/test';
import { parseExport } from '../../src/engine/verify';
import { expectAccessible, expectReady } from './privacy';

const family = parseExport(readFileSync(new URL('../../../data/export/reed-v-norman.json', import.meta.url), 'utf8'));
const asof = Object.keys(family.expected).sort().at(-1)!;
const owners = family.expected[asof];
const names = new Map(family.facts.people.map(({ id, name }) => [id, name]));

test('worksheet_shows_the_export_quote_and_its_scanned_text', async ({ page }) => {
  const death = family.deaths[0];
  const share = death.shares.find(({ heir }) => heir === 'jc-reed')!;
  const quote = family.quotes.find(({ era, id }) => era === death.era && id === share.quote_id)!;
  expect(quote.reading_text).not.toBe(quote.text);
  await page.goto('./#/worksheet');
  await expectReady(page);
  const step = page.locator('[data-worksheet-owner="jc-reed"] [data-worksheet-line]').first();
  await expect(step.getByRole('link', { name: quote.cite, exact: true })).toHaveAttribute('href', quote.url);
  const reading = step.locator('[data-quote-key]');
  await expect(reading).toHaveAttribute('cite', quote.url);
  expect(await reading.textContent()).toBe(quote.reading_text);
  const scanned = step.locator('[data-scanned-text]');
  await expect(scanned).toBeHidden();
  await step.getByText('Text as scanned', { exact: true }).click();
  await expect(scanned).toBeVisible();
  expect(await scanned.textContent()).toBe(quote.text);
});

test('print_css_has_every_owner_and_statute_line', async ({ page, browserName }, testInfo) => {
  await page.goto('./#/worksheet');
  await expectReady(page);
  const table = page.getByRole('table', { name: 'Owner shares' });
  await expect(table.locator('tbody tr')).toHaveCount(owners.length);
  for (const { owner, num, den, paths } of owners) {
    const row = table.getByRole('row').filter({ has: page.getByRole('rowheader', { name: names.get(owner), exact: true }) });
    const fraction = row.getByText(`${num}/${den}`, { exact: true });
    await expect(fraction).toBeVisible();
    await expect(fraction).toHaveCSS('white-space', 'nowrap');
    const details = page.locator(`[data-worksheet-owner="${owner}"]`);
    await expect(details.locator('[data-worksheet-line]')).toHaveCount(Number(paths));
    await expect(details.locator('blockquote').first()).toBeVisible();
  }
  const decimal = table.getByText('0.625', { exact: true });
  await expect(decimal).toBeVisible();
  await expect(decimal).toHaveCSS('white-space', 'nowrap');
  await expectAccessible(page, testInfo);
  await page.emulateMedia({ media: 'print' });
  await expect(page.getByRole('banner')).toBeHidden();
  await expect(page.getByRole('button', { name: 'Print worksheet' })).toBeHidden();
  if (browserName === 'chromium') {
    const file = testInfo.outputPath('worksheet.pdf');
    await page.pdf({ path: file, preferCSSPageSize: true });
    const normalize = (text: string) => text.replace(/-\s*\n\s*/g, '-').replace(/\s+/g, ' ').trim();
    const extracted = normalize(execFileSync('pdftotext', ['-layout', file, '-'], { encoding: 'utf8' }));
    for (const { owner } of owners) expect(extracted).toContain(names.get(owner)!);
    const statutes = await page.locator('[data-worksheet-owner] [data-quote-key]').allTextContents();
    expect(statutes.length).toBeGreaterThan(0);
    for (const line of new Set(statutes)) expect(extracted).toContain(normalize(line));
    expect(extracted).toContain(normalize('Georgia, Florida and New York only. A worksheet to bring to a lawyer. Not legal advice.'));
    const info = execFileSync('pdfinfo', [file], { encoding: 'utf8' });
    expect(info).toMatch(/612 x 792 pts \(letter\)/);
    // One page per owner, each with its address and age blanks, plus the front matter (heading and
    // shares, papers, assumptions) and the legal-help page: no owner's lines spill onto a page of their own.
    expect(Number(/^Pages:\s+(\d+)/m.exec(info)?.[1])).toBeLessThanOrEqual(owners.length + 5);
  }
});

// Each owner's section says which facts are still missing, or, for an owner living on record with
// no estate to settle, says so: never both. Which one each owner gets comes from the export.
test('each owner says the facts still missing, or that none were found, not both', async ({ page }) => {
  const reed = parseExport(readFileSync(new URL('../../../data/export/reed-v-norman.json', import.meta.url), 'utf8'));
  const people = new Map(reed.facts.people.map((person) => [person.id, person]));
  let none = 0;
  let missing = 0;
  for (const [route, year, asof] of [['./#/worksheet?asof=1920-12-31', '1920', '1920-12-31'],
    ['./#/worksheet?asof=1899-12-31', '1899', '1899-12-31']]) {
    // A fresh load each time, so no section from the last date is counted.
    await page.goto('about:blank');
    await page.goto(route);
    await expectReady(page);
    await expect(page.locator('[data-worksheet] time').first()).toContainText(year);
    const sections = page.locator('[data-worksheet-owner]');
    await expect(sections.first()).toBeVisible();
    expect(await sections.count()).toBe(reed.expected[asof].length);
    for (const { owner, died_unsettled: unsettled } of reed.expected[asof]) {
      const line = page.locator(`[data-worksheet-owner="${owner}"] [data-missing-facts]`);
      await expect(line).toHaveCount(1);
      const alive = people.get(owner)?.alive_on;
      const bornTo = people.get(owner)?.born_to;
      if (!unsettled && alive && alive >= asof && (!bornTo || bornTo <= asof || alive === asof)) {
        none++;
        await expect(line, owner).toHaveText('No living status or estate to confirm for this owner.');
      } else {
        missing++;
        await expect(line, owner).toHaveText(/^Facts still missing\. \S/);
      }
    }
    await expect(page.getByText('No missing fact recorded')).toHaveCount(0);
  }
  expect(none).toBeGreaterThan(0);
  expect(missing).toBeGreaterThan(0);
});

test('loading_strip_never_prints', async ({ page }) => {
  await page.goto('./#/worksheet');
  await expectReady(page);
  // The page's own strip stays a moment after the engine is ready, while it docks into the
  // header. Wait until the page removes it, put the same strip back so the check does not
  // depend on timing, then print: it must not cover the worksheet.
  const strip = page.locator('[data-honest-loader]');
  await expect(strip).toHaveCount(0);
  await page.evaluate(() => {
    const strip = document.createElement('div');
    strip.className = 'honest-loader';
    strip.setAttribute('data-honest-loader', '');
    strip.textContent = 'Engine 7.3 MB';
    document.getElementById('loader-root')!.append(strip);
  });
  await expect(strip).toBeVisible();
  await page.emulateMedia({ media: 'print' });
  await expect(strip).toBeHidden();
  await expect(page.locator('.worksheet [data-share-limit]')).toBeVisible();
});

test('says_not_legal_advice', async ({ page }) => {
  await page.goto('./#/worksheet');
  await expectReady(page);
  // The worksheet's own line says where the rules apply and what it is for (agreed with the phones).
  await expect(page.getByRole('main').getByText('Georgia, Florida and New York only. A worksheet to bring to a lawyer. Not legal advice.', { exact: true })).toBeVisible();
});

test('worksheet_names_each_familys_verified_export_digest', async ({ page }) => {
  // Each court family's worksheet names the export file the page checked, not the whole store.
  for (const [id, route] of [['reed-v-norman', './#/worksheet'], ['frady-v-irvin', './#/worksheet?family=frady-v-irvin']]) {
    const bytes = readFileSync(new URL(`../../../data/export/${id}.json`, import.meta.url));
    const digest = createHash('sha256').update(bytes).digest('hex');
    await page.goto(route);
    await expectReady(page);
    const label = page.locator('[data-worksheet] .record-label');
    await expect(label).toContainText(`Export SHA-256 ${digest}`);
    await expect(label).not.toContainText('Source store');
  }
});

test('the worksheet lists the no-other-heirs lines to confirm and where to get free legal help', async ({ page }, testInfo) => {
  await page.goto('./#/worksheet');
  await expectReady(page);
  const main = page.getByRole('main');
  await expect(main.getByText(/^As of /)).toHaveText('As of December 31, 1920');
  // One line per decedent on the owner paths: who the record holds, and the petition form's
  // statement left unchecked for the family to confirm.
  const heirs = main.locator('[data-worksheet-heirs]');
  await expect(heirs.getByRole('heading', { level: 2 })).toHaveText('No other heirs');
  await expect(heirs.locator('[data-heir-record]')).toHaveText([
    'Children of J. J. Reed on record: J. C. Reed.',
    'Children of Rachel Norman Reed on record: a son of Rachel Norman Reed by her first marriage, Elizabeth Norman Reed, J. B. Norman and J. C. Reed.',
  ]);
  await expect(heirs.locator('[data-heir-confirm]')).toHaveText(Array(2).fill('☐ To confirm: No other children, born, adopted, living, or deceased.'));
  const source = heirs.locator('details');
  await expect(source).not.toHaveAttribute('open');
  await source.locator('summary').click();
  await expect(source.getByRole('link', { name: /GPCSF 3/ })).toHaveAttribute('href',
    'https://gaprobate.gov/wp-content/uploads/2024/04/GPCSF-3-Petition-for-Letters-of-Administration.pdf');
  await expect(source.locator('[data-heir-source-quote]')).toHaveText([
    '"Decedent was or was not married at the time of his death and had no children born, adopted, living, or deceased, other than listed herein"',
    '"Decedent had no other siblings half or whole other than those listed herein"',
  ]);

  // Free legal help: each link on its own line, with what it covers.
  const help = main.locator('[data-worksheet-help]');
  await expect(help.getByRole('heading', { level: 2 })).toHaveText('Free legal help');
  const links = help.locator('[data-legal-help] a');
  await expect(links).toHaveText(['Georgia Heirs Property Law Center', 'Georgia Legal Services Program', 'Atlanta Legal Aid Society']);
  expect(await links.evaluateAll((anchors) => anchors.map((anchor) => anchor.getAttribute('href')))).toEqual([
    'https://www.gaheirsproperty.org/apply-for-assistance',
    'https://www.glsp.org/who-we-are/',
    'https://atlantalegalaid.org/get-help-2/',
  ]);
  await expect(help.locator('[data-legal-help] p:not(:has(a))')).toHaveText([
    'Heirs property. Free, but it cannot take every case.',
    "Low incomes, in 154 of Georgia's 159 counties, outside metro Atlanta.",
    'Low incomes, mainly in Clayton, Cobb, DeKalb, Fulton and Gwinnett counties.',
  ]);
  await expect(help.locator('[data-legal-help-source]')).toHaveCount(3);
  await expectAccessible(page, testInfo);
});

// On a date after an owner's own death that isn't worked out (1950 here), the CLI lists no owners. The worksheet
// keeps that share with the estate, as the land bar does, and marks the row in words.
test('an owner whose estate is not worked out is marked in the shares table', async ({ page }, testInfo) => {
  const jones = parseExport(readFileSync(new URL('../../../data/export/jones-v-alexander.json', import.meta.url), 'utf8'));
  // Today's worksheet, on a day pinned after the 1950 death, and the CLI asked about the same day.
  const date = '1951-06-15';
  const open = jones.deaths.filter(({ person, settled }) => !settled
    && jones.facts.people.find(({ id }) => id === person)!.died_to! <= date).map(({ person }) => person);
  expect(open).toEqual(['nunnally-daughter']);
  let cli = '';
  try {
    execFileSync('uv', ['run', '--frozen', 'everyheir', 'holdings', '--family', 'jones-v-alexander', '--asof', date], {
      cwd: new URL('../../../', import.meta.url), encoding: 'utf8', stdio: 'pipe',
    });
  } catch (error) {
    const { status, stdout, stderr } = error as { status: number; stdout: string; stderr: string };
    expect(status).toBe(1);
    cli = `${stdout}${stderr}`;
  }
  expect(cli).toContain(`no owners on ${date}`);

  // The slider stops at the last worked-out death, so a court family reaches this through today's worksheet.
  await page.clock.setFixedTime(new Date(`${date}T12:00:00`));
  await page.goto('./#/worksheet?family=jones-v-alexander&date=today');
  await expectReady(page);
  await expect(page.locator('[data-worksheet] time').first()).toHaveAttribute('datetime', date);
  const table = page.locator('[data-worksheet] .worksheet-shares');
  await expect(table.locator('tbody tr')).toHaveCount(3);
  const name = jones.facts.people.find(({ id }) => id === 'nunnally-daughter')!.name;
  await expect(table.getByRole('rowheader')).toHaveCount(3);
  await expect(table.getByRole('rowheader', { name: `${name} estate not worked out`, exact: true })).toHaveCount(1);
  await expect(table.locator('.worksheet-estate')).toHaveCount(1);
  const line = page.locator('[data-worksheet-unsettled]');
  await expect(line).toHaveText(`The estate of ${name} is not worked out, so that share stays with the estate.`);
  await expect(page.getByRole('button', { name: 'Print worksheet' })).toBeVisible();
  await expectAccessible(page, testInfo);
  // Both marks print.
  await page.emulateMedia({ media: 'print' });
  await expect(table.locator('.worksheet-estate')).toBeVisible();
  await expect(line).toBeVisible();
  await page.emulateMedia({ media: 'screen' });

  // A date with every estate worked out marks nothing.
  await page.goto('about:blank');
  await page.goto('./#/worksheet?asof=1920-12-31');
  await expectReady(page);
  await expect(page.locator('[data-worksheet] .worksheet-shares tbody tr').first()).toBeVisible();
  await expect(page.locator('.worksheet-estate, [data-worksheet-unsettled]')).toHaveCount(0);
});

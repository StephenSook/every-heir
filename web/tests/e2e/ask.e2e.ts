import { readFileSync } from 'node:fs';
import { expect, test, type Request } from '@playwright/test';
import { expectAccessibleFromTop, expectReady } from './privacy';
import { visualLines } from './text-lines';
import { expectFoldedCode } from './refusal-codes';

test('the Judge box reads the land graph, recovers from an error and refuses a write', async ({ context, page }) => {
  const requests: Request[] = [];
  context.on('request', (request) => requests.push(request));
  const date = '1919-12-31';
  const landRoute = `#/?asof=${date}`;
  await page.goto(`./${landRoute}`);
  await expectReady(page);
  const land = page.locator('.land-owners');
  const landRows = land.locator('[data-owner]');
  await expect(land).toHaveAttribute('data-holdings-asof', date);
  const reed = land.locator('[data-owner="jc-reed"]');
  await expect(reed).toBeVisible();
  const count = await landRows.count();
  const num = await reed.getAttribute('data-num');
  const den = await reed.getAttribute('data-den');
  expect(num).toMatch(/^\d+$/);
  expect(den).toMatch(/^\d+$/);

  await page.evaluate(() => { location.hash = '#/judge'; });
  const ask = page.getByRole('region', { name: 'Ask the graph', exact: true });
  const query = ask.getByRole('textbox', { name: 'Cypher query', exact: true });
  const run = ask.getByRole('button', { name: 'Run', exact: true });
  const results = ask.getByRole('region', { name: 'Results', exact: true });
  await expect(query).toBeVisible();
  const requestCount = requests.length;
  const judgeUrl = page.url();
  const storage = () => page.evaluate(() => ({ local: { ...localStorage }, session: { ...sessionStorage } }));
  const beforeStorage = await storage();

  await ask.getByRole('button', { name: /^Who owns what share/ }).click();
  await expect(ask.getByLabel('$as_of', { exact: true })).toHaveValue(date);
  await run.press('Enter');
  const reedCells = results.getByRole('row').filter({ hasText: 'J. C. Reed' }).getByRole('cell');
  await expect(reedCells.nth(2)).toHaveText(num!);
  await expect(reedCells.nth(3)).toHaveText(den!);

  await query.fill('this is not cypher');
  await run.click();
  await expect(results.getByRole('alert')).toContainText('syntax error');

  await ask.getByRole('button', { name: /^Which deaths are on record/ }).click();
  await run.click();
  await expect(results.getByRole('row').filter({ hasText: 'J. J. Reed' })).toBeVisible();

  await query.fill("MATCH (t:Tract {id: 'reed-premises'}) CREATE (:Person {id: 'ask-test-only', name: 'Extra owner'})-[:HELD {num: 1, den: 1}]->(t)");
  await run.click();
  await expect(results.getByRole('alert')).toContainText('read-only');
  expect(page.url()).toBe(judgeUrl);
  expect(await storage()).toEqual(beforeStorage);
  expect(requests.slice(requestCount).map((request) => request.url())).toEqual([]);

  // Move the date and move back so the land reads the same graph again.
  await page.evaluate(() => { location.hash = '#/?asof=1920-12-31'; });
  await expect(land).toHaveAttribute('data-holdings-asof', '1920-12-31');
  await page.evaluate((hash) => { location.hash = hash; }, landRoute);
  await expect(land).toHaveAttribute('data-holdings-asof', date);
  await expect(landRows).toHaveCount(count);
});

test('the Judge box drops its rows when the date or the family changes', async ({ page }) => {
  await page.goto('./#/judge');
  await expectReady(page);
  const ask = page.getByRole('region', { name: 'Ask the graph', exact: true });
  const query = ask.getByRole('textbox', { name: 'Cypher query', exact: true });
  const rows = ask.getByRole('region', { name: 'Results', exact: true }).getByRole('row');
  const run = ask.getByRole('button', { name: 'Run', exact: true });
  await ask.getByRole('button', { name: /^Who owns what share/ }).click();
  await run.click();
  await expect(rows.filter({ hasText: 'J. C. Reed' })).not.toHaveCount(0);
  const question = await query.inputValue();

  // A new date: the question stays and runs again for the new date, so no row read for the old
  // date shows (the result is tied to the date it was read for).
  await page.evaluate(() => { location.hash = '#/judge?asof=1919-12-31'; });
  await expect(query).toHaveValue(question);
  await expect(ask.getByLabel('$as_of', { exact: true })).toHaveValue('1919-12-31');
  await expect(rows.filter({ hasText: 'J. C. Reed' })).not.toHaveCount(0);
  await run.click();
  await expect(rows.filter({ hasText: 'J. C. Reed' })).not.toHaveCount(0);

  // A new family, opened from the land: nothing from Reed's graph is on the Judge page.
  await page.evaluate(() => { location.hash = '#/?family=roach-v-roach'; });
  await expectReady(page);
  await expect(page.locator('#land').getByText('Roach v. Roach (Ga. 2009)', { exact: true })).toBeVisible();
  await page.evaluate(() => { location.hash = '#/judge'; });
  await expect(ask).toBeVisible();
  // The box opens with the first question run on Roach's graph.
  await expect(rows.filter({ hasText: 'roach-child-1' })).not.toHaveCount(0);
  await expect(ask.getByText('J. C. Reed')).toHaveCount(0);
});

test("the rule-era question says an unedited page holds only this family's eras", async ({ page }) => {
  const note = "Unedited, this page holds only the rule eras this family's deaths were settled under. An edit or your own family loads every era, and the full store in the repo holds every era.";
  // The judge page asks the family the land holds, so open Frady's land first.
  await page.goto('./#/?family=frady-v-irvin');
  await expectReady(page);
  await page.evaluate(() => { location.hash = '#/judge'; });
  const ask = page.getByRole('region', { name: 'Ask the graph', exact: true });
  const query = ask.getByRole('textbox', { name: 'Cypher query', exact: true });
  await ask.getByRole('button', { name: /^Which Georgia rule eras wait on a widow's election/ }).click();
  await expect(query).toHaveValue(/requires_election/);
  await expect(ask.getByText(note, { exact: true })).toBeVisible();
  await expect(query).toHaveAccessibleDescription(note);
  await ask.getByRole('button', { name: 'Run', exact: true }).click();
  // The graph holds one family, so an empty answer names it.
  await expect(ask.getByRole('region', { name: 'Results', exact: true }).getByRole('status'))
    .toHaveText(/^No rows\. This graph holds one family, Frady v\. Irvin \(.+\)\.$/);
  // A typed query is not the preset, so the note goes with it.
  await query.fill('RETURN 1 AS one');
  await expect(ask.getByText(note, { exact: true })).toHaveCount(0);
});

test("the holdings question says it doesn't check a death's date range", async ({ page }) => {
  const note = "This query doesn't check for a death whose date range covers the date. The next question does.";
  await page.goto('./#/judge');
  await expectReady(page);
  const ask = page.getByRole('region', { name: 'Ask the graph', exact: true });
  const query = ask.getByRole('textbox', { name: 'Cypher query', exact: true });
  await ask.getByRole('button', { name: /^Who owns what share/ }).click();
  await expect(query).toHaveValue(/PASSED_TO/);
  await expect(query).toHaveAccessibleDescription(note);
  // The next preset is the date-range check itself.
  const presets = ask.getByRole('list', { name: 'Preset questions' }).getByRole('button');
  await expect(presets.nth(1)).toHaveText(/^Whose death may or may not have happened by that date/);
  await presets.nth(1).click();
  await expect(query).toHaveValue(/died_to/);
  await expect(ask.getByText(note, { exact: true })).toHaveCount(0);
});

test('the Ask results keep each cell on one line and scroll sideways on a phone', async ({ page }) => {
  await page.goto('./#/judge');
  await expectReady(page);
  const ask = page.getByRole('region', { name: 'Ask the graph', exact: true });
  await ask.getByRole('button', { name: /^Who owns what share/ }).click();
  await ask.getByRole('button', { name: 'Run', exact: true }).click();
  const table = ask.getByRole('group', { name: 'Query result table' });
  await expect(table.getByRole('row')).toHaveCount(9);
  for (const cell of await table.locator('th, td').all()) {
    expect((await visualLines(cell)).length, await cell.textContent() ?? '').toBeLessThanOrEqual(1);
  }
  if ((page.viewportSize()?.width ?? 0) < 900) {
    const box = await table.evaluate((group) => ({ wider: group.scrollWidth > group.clientWidth,
      right: group.getBoundingClientRect().right, page: document.documentElement.clientWidth }));
    expect(box.wider).toBe(true);
    // Within 1 px: the table's right edge is a subpixel, the page width a whole pixel.
    expect(box.right).toBeLessThanOrEqual(box.page + 1);
  }
});

test('an Ask result from before an edit is gone after it, and a new run reads the edited graph', async ({ page }) => {
  await page.goto('./#/judge');
  await expectReady(page);
  const ask = page.getByRole('region', { name: 'Ask the graph', exact: true });
  const status = ask.getByRole('region', { name: 'Results', exact: true }).getByRole('status');
  await ask.getByRole('button', { name: /^Who owns what share/ }).click();
  await ask.getByRole('button', { name: 'Run', exact: true }).click();
  await expect(status).toHaveText('8 rows shown.');

  // Edit the family on the land: a late heir makes nine owners.
  await page.evaluate(() => { location.hash = '#/'; });
  await page.getByRole('button', { name: 'Add a late heir', exact: true }).click();
  await page.getByRole('dialog', { name: 'Add a late heir' }).getByRole('button', { name: 'Yes', exact: true }).click();
  await expect(page.getByRole('heading', { level: 1 })).toContainText('9 owners');

  // Back on the judge page, no row from the old graph shows as current.
  await page.evaluate(() => { location.hash = '#/judge'; });
  await expect(ask).toBeVisible();
  // The box opens with the first question already run, on the edited graph.
  await expect(status).toHaveText('9 rows shown.');
  await ask.getByRole('button', { name: /^Who owns what share/ }).click();
  await ask.getByRole('button', { name: 'Run', exact: true }).click();
  await expect(status).toHaveText('9 rows shown.');
});

test("a person id in an Ask result opens that person's paths on the date the query read", async ({ page }) => {
  await page.goto('./#/?asof=1919-12-31');
  await expectReady(page);
  await page.evaluate(() => { location.hash = '#/judge'; });
  const ask = page.getByRole('region', { name: 'Ask the graph', exact: true });
  await ask.getByRole('button', { name: /^Who owns what share/ }).click();
  await expect(ask.getByRole('textbox', { name: '$as_of', exact: true })).toHaveValue('1919-12-31');
  await ask.getByRole('button', { name: 'Run', exact: true }).click();
  const table = ask.getByRole('group', { name: 'Query result table' });
  const link = table.getByRole('link', { name: 'jc-reed', exact: true });
  await expect(link).toHaveAttribute('href', '#/owner/jc-reed?asof=1919-12-31');
  // Only the owner column holds person ids: names and shares stay plain text.
  await expect(table.getByRole('link')).toHaveCount(await table.locator('tbody tr').count());
  await link.click();
  await expect(page).toHaveURL(/#\/owner\/jc-reed\?asof=1919-12-31$/);
  await expect(page.locator('[data-share-path]').getByRole('heading', { name: 'J. C. Reed', exact: true })).toBeVisible();
});

test("a person link from another court family opens that family's land, not Reed's", async ({ page }) => {
  const roach = page.locator('#land').getByText('Roach v. Roach (Ga. 2009)', { exact: true });
  await page.goto('./#/?family=roach-v-roach');
  await expectReady(page);
  await expect(roach).toBeVisible();
  await page.evaluate(() => { location.hash = '#/judge'; });
  const ask = page.getByRole('region', { name: 'Ask the graph', exact: true });
  await ask.getByRole('button', { name: /^Who owns what share/ }).click();
  await ask.getByRole('button', { name: 'Run', exact: true }).click();
  const link = ask.getByRole('group', { name: 'Query result table' }).getByRole('link', { name: 'roach-child-1', exact: true });
  await expect(link).toHaveAttribute('href', /^#\/owner\/roach-child-1\?family=roach-v-roach&asof=\d{4}-\d{2}-\d{2}$/);
  await link.click();
  await expect(roach).toBeVisible();
  await expect(page.locator('[data-share-path]').getByRole('heading', { name: 'his son who signed the December 1993 deed', exact: true })).toBeVisible();
});

test("a person link for a date after the land's last year opens that year's end and says so", async ({ page }) => {
  await page.goto('./#/judge');
  await expectReady(page);
  const ask = page.getByRole('region', { name: 'Ask the graph', exact: true });
  await ask.getByRole('button', { name: /^Who owns what share/ }).click();
  await ask.getByRole('textbox', { name: '$as_of', exact: true }).fill('2026-12-31');
  await ask.getByRole('button', { name: 'Run', exact: true }).click();
  // Reed's slider runs to 1921, the year after the last settled death.
  const link = ask.getByRole('group', { name: 'Query result table' }).getByRole('link', { name: 'jc-reed', exact: true });
  await expect(link).toHaveAttribute('href', '#/owner/jc-reed?asof=1921-12-31');
  await expect(ask.getByText('The person links ask for December 31, 1921, the land\'s last date.', { exact: true })).toBeVisible();
  await link.click();
  await expect(page.locator('.land-case time')).toHaveAttribute('datetime', '1921-12-31');
  await expect(page.getByRole('slider', { name: 'Year' })).toHaveAttribute('max', '1921');
  await expect(page.locator('[data-share-path]').getByRole('heading', { name: 'J. C. Reed', exact: true })).toBeVisible();
});

test('a person link from a family with no recorded death names the family and no date', async ({ page }) => {
  await page.goto('./#/?family=bell-v-carter');
  await expectReady(page);
  await expect(page.locator('#land').getByText('Bell v. Carter (Ga. 1912)', { exact: true })).toBeVisible();
  await page.evaluate(() => { location.hash = '#/judge'; });
  const ask = page.getByRole('region', { name: 'Ask the graph', exact: true });
  await ask.getByRole('button', { name: /^Who owns what share/ }).click();
  await ask.getByRole('button', { name: 'Run', exact: true }).click();
  const link = ask.getByRole('group', { name: 'Query result table' }).getByRole('link', { name: 'mary-a-carter', exact: true });
  await expect(link).toHaveAttribute('href', '#/owner/mary-a-carter?family=bell-v-carter');
  await link.click();
  await expect(page.locator('[data-share-path]').getByRole('heading', { name: 'Mary A. Carter', exact: true })).toBeVisible();
});

test('a person link to someone Edit family added opens their paths', async ({ page }) => {
  await page.goto('./#/');
  await expectReady(page);
  await page.getByRole('button', { name: 'Add a late heir', exact: true }).click();
  await page.getByRole('dialog', { name: 'Add a late heir' }).getByRole('button', { name: 'Yes', exact: true }).click();
  await expect(page.getByRole('heading', { level: 1 })).toContainText('9 owners');
  await page.evaluate(() => { location.hash = '#/judge'; });
  const ask = page.getByRole('region', { name: 'Ask the graph', exact: true });
  await ask.getByRole('button', { name: /^Who owns what share/ }).click();
  await ask.getByRole('button', { name: 'Run', exact: true }).click();
  await ask.getByRole('group', { name: 'Query result table' }).getByRole('link', { name: 'reed-late-heir', exact: true }).click();
  await expect(page.locator('[data-share-path]').getByRole('heading', { name: 'Late heir (example)', exact: true })).toBeVisible();
});

test('the box opens with the first question run, and a question runs as soon as it is chosen', async ({ page }, testInfo) => {
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.goto('./#/judge');
  await expectReady(page);
  const ask = page.getByRole('region', { name: 'Ask the graph', exact: true });
  const query = ask.getByRole('textbox', { name: 'Cypher query', exact: true });
  const results = ask.getByRole('region', { name: 'Results', exact: true });
  const status = results.getByRole('status');
  // The first preset, already run: its query from the MATCH line, its comments behind About.
  await expect(status).toHaveText('8 rows shown.');
  await expect(results.getByRole('row').filter({ hasText: 'J. C. Reed' })).toHaveCount(1);
  await expect(query).toHaveValue(/^MATCH \(t:Tract \{id: \$tract\}\)/);
  const about = ask.locator('details.ask-about');
  await expect(about).not.toHaveAttribute('open', '');
  const comments = readFileSync(new URL('../../../cypher/holdings.cypher', import.meta.url), 'utf8')
    .split('\n').filter((line) => line.startsWith('//')).map((line) => line.replace(/^\/\/\s?/, '')).join(' ');
  await about.getByText('About this query', { exact: true }).click();
  await expect(about.locator('p')).toHaveText(comments);
  // Opening About scrolls the page part-way, which can leave a control under the sticky header.
  await expectAccessibleFromTop(page, testInfo);

  // Choosing a question runs it and brings its result into view; from the keyboard, focus stays on
  // the question. (WebKit never focuses a button on a mouse click.)
  await page.evaluate(() => scrollTo(0, 0));
  const deaths = ask.getByRole('button', { name: /^Which deaths are on record/ });
  await deaths.focus();
  await deaths.press('Enter');
  await expect(results.getByRole('row').filter({ hasText: 'J. J. Reed' })).toBeVisible();
  await expect(results.getByRole('heading', { name: 'Results', exact: true })).toBeInViewport();
  await expect(deaths).toBeFocused();
  await expect(query).toHaveValue(/^MATCH \(p:Person\) WHERE p\.died_from IS NOT NULL/);
});

// A query that returns paths gets them drawn beside the table, as the owner panel draws a share's
// lines, and each table cell reads the path with its exact shares.
test('a path result is drawn beside the table, the first three when there are more', async ({ page }, testInfo) => {
  await page.goto('./#/judge');
  await expectReady(page);
  const ask = page.getByRole('region', { name: 'Ask the graph', exact: true });
  const query = ask.getByRole('textbox', { name: 'Cypher query', exact: true });
  const run = ask.getByRole('button', { name: 'Run', exact: true });
  const results = ask.getByRole('region', { name: 'Results', exact: true });
  await expect(results.getByRole('status')).toHaveText('8 rows shown.');
  await query.fill("MATCH p = (:Tract {id: 'reed-premises'})<-[:HELD]-(:Person)-[:PASSED_TO]->{0,30}(:Person {id: 'jc-reed'}) RETURN p");
  await run.click();
  await expect(results.getByRole('status')).toHaveText('2 rows shown.');
  const drawings = results.getByRole('img');
  await expect(drawings).toHaveCount(2);
  await expect(results.getByRole('img', { name: 'J. J. Reed held 1/1 of the premises in dispute, Catoosa County. J. J. Reed passed 1/2 to J. C. Reed', exact: true })).toBeVisible();
  await expect(results.getByRole('cell', { name: '(the premises in dispute, Catoosa County)<-[:HELD 1/1]-(J. J. Reed)-[:PASSED_TO 1/2]->(J. C. Reed)', exact: true })).toBeVisible();
  await expect(results.locator('.ask-paths-note')).toHaveCount(0);
  await expectAccessibleFromTop(page, testInfo);

  await query.fill('MATCH p = (:Person)-[:PASSED_TO]->(:Person) RETURN p');
  await run.click();
  await expect(drawings).toHaveCount(3);
  const shown = Number((await results.getByRole('status').textContent())!.match(/^(\d+) rows shown/)![1]);
  expect(shown).toBeGreaterThan(3);
  await expect(results.locator('.ask-paths-note')).toHaveText(`3 of ${shown} paths drawn. The table has them all.`);
});

test('the Reed owner routes can be drawn as one graph and split again', async ({ page }, testInfo) => {
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.goto('./#/judge?asof=1920-12-31');
  await expectReady(page);
  const ask = page.getByRole('region', { name: 'Ask the graph', exact: true });
  const results = ask.getByRole('region', { name: 'Results', exact: true });
  const table = results.getByRole('table', { name: 'Results', exact: true });
  const drawings = results.getByRole('img');
  await expect(results.getByRole('status')).toHaveText('8 rows shown.');
  await ask.getByRole('button', { name: /^How do the records link each owner/ }).click();
  await expect(table.getByRole('columnheader', { name: 'route', exact: true })).toBeVisible();
  await expect(drawings).toHaveCount(3);

  const routes = await table.locator('tbody td:nth-child(5)').allTextContents();
  expect(routes.length).toBeGreaterThan(3);
  const people = new Set(routes.flatMap((route) =>
    route.split(/<?-\[:(?:CHILD_OF|MARRIED)\]->?/).map((node) => node.slice(1, -1))));
  expect(people.size).toBeGreaterThan(3);
  const tableText = await table.innerText();

  const combine = results.getByRole('button', { name: 'Draw as one graph', exact: true });
  await expect(combine).not.toHaveAttribute('aria-pressed');
  await combine.click();
  await expect(drawings).toHaveCount(1);
  const merged = drawings.and(results.getByRole('img', { name: `All ${routes.length} paths as one graph`, exact: true }));
  await expect(merged).toBeVisible();
  const names = await merged.locator('[data-diamond-node]').evaluateAll((nodes) => nodes.map((node) =>
    Array.from(node.querySelectorAll('text'), (line) => line.textContent).join(' ')));
  expect(names.sort()).toEqual([...people].sort());
  await expectAccessibleFromTop(page, testInfo);

  const split = results.getByRole('button', { name: 'Draw each path', exact: true });
  await expect(split).not.toHaveAttribute('aria-pressed');
  await split.click();
  await expect(drawings).toHaveCount(3);
  await expect(combine).toBeVisible();
  expect(await table.innerText()).toBe(tableText);
});

test('a question with a value the graph cannot give waits for it', async ({ page }) => {
  await page.goto('./#/?family=roach-v-roach');
  await expectReady(page);
  await page.evaluate(() => { location.hash = '#/judge'; });
  const ask = page.getByRole('region', { name: 'Ask the graph', exact: true });
  const status = ask.getByRole('region', { name: 'Results', exact: true }).getByRole('status');
  await expect(status).toHaveText(/rows? shown\.$/);
  // Roach has no default person for $x, so the question loads, does not run, and asks for it by name.
  await ask.getByRole('button', { name: /^Which descendants could take a share of a death/ }).click();
  const person = ask.getByRole('combobox', { name: '$x', exact: true });
  await expect(person).toBeFocused();
  await expect(status).toHaveText('');
  await person.selectOption({ label: 'a son of Joseph S. Roach, Sr. (the 1998 decedent)' });
  await ask.getByRole('button', { name: 'Run', exact: true }).click();
  await expect(status).not.toHaveText('');
});

test("on a date the land refuses, Ask doesn't run a question that skips the date-range check", async ({ page }) => {
  await page.goto('./#/?asof=1920-06-01');
  await expectReady(page);
  await expectFoldedCode(page.locator('[data-holdings-asof="1920-06-01"]'), 'as_of_unclear');
  await page.evaluate(() => { location.hash = '#/judge'; });
  const ask = page.getByRole('region', { name: 'Ask the graph', exact: true });
  const query = ask.getByRole('textbox', { name: 'Cypher query', exact: true });
  const results = ask.getByRole('region', { name: 'Results', exact: true });
  const status = results.getByRole('status');
  // It opens with the question that finds the death whose date range covers the date.
  await expect(query).toHaveValue(/died_to/);
  await expect(status).toHaveText(/rows? shown\.$/);
  await expect(results.getByRole('table', { name: 'Results' })).toBeVisible();
  // The holdings question loads with its note and waits for Run.
  await ask.getByRole('button', { name: /^Who owns what share/ }).click();
  await expect(query).toHaveValue(/PASSED_TO/);
  await expect(query).toHaveAccessibleDescription("This query doesn't check for a death whose date range covers the date. The next question does.");
  await expect(status).toHaveText('');
});

test('a date that changes while a question loads gets that question run for the new date', async ({ page }) => {
  // Hold each preset load for a moment, so the date changes before it arrives.
  await page.addInitScript(() => {
    const BaseWorker = window.Worker;
    window.Worker = class extends BaseWorker {
      postMessage(message: { kind?: string }, transfer?: Transferable[] | StructuredSerializeOptions) {
        const post = () => Array.isArray(transfer) ? super.postMessage(message, transfer) : super.postMessage(message, transfer);
        if (message?.kind === 'ask_preset') setTimeout(post, 600);
        else post();
      }
    };
  });
  await page.goto('./#/judge');
  await expectReady(page);
  const ask = page.getByRole('region', { name: 'Ask the graph', exact: true });
  const rows = ask.getByRole('region', { name: 'Results', exact: true }).getByRole('row');
  await page.evaluate(() => { location.hash = '#/judge?asof=1919-12-31'; });
  await expect(ask.getByLabel('$as_of', { exact: true })).toHaveValue('1919-12-31');
  await expect(rows.filter({ hasText: 'J. C. Reed' })).not.toHaveCount(0);
});

// The graph holds the one family the land does. Two of its people in one question answer both; a
// person from another court family gets no rows, and the answer says which family the graph holds.
test('a question about another family says the graph holds one family', async ({ page }) => {
  await page.goto('./');
  await expectReady(page);
  await page.evaluate(() => { location.hash = '#/judge'; });
  const ask = page.getByRole('region', { name: 'Ask the graph', exact: true });
  const query = ask.getByRole('textbox', { name: 'Cypher query', exact: true });
  const run = ask.getByRole('button', { name: 'Run', exact: true });
  const status = ask.getByRole('region', { name: 'Results', exact: true }).getByRole('status');
  await query.fill("MATCH (p:Person) WHERE p.id IN ['jj-reed', 'rachel-norman-reed'] RETURN p.name AS name");
  await run.click();
  await expect(status).toHaveText('2 rows shown.');
  // Mollie Nunnally is in Jones v. Alexander, not in Reed's graph.
  await query.fill("MATCH (p:Person {id: 'mollie-nunnally'}) RETURN p.name AS name");
  await run.click();
  await expect(status).toHaveText(/^No rows\. This graph holds one family, Reed v\. Norman \(.+\)\.$/);

  // An edited family's graph isn't the record's: the answer names it as the land's headline does.
  await page.evaluate(() => { location.hash = '#/'; });
  await expectReady(page);
  await page.getByRole('button', { name: 'Edit family' }).click();
  const sheet = page.getByRole('dialog', { name: 'Edit family' });
  await sheet.getByRole('tab', { name: 'Change a date' }).click();
  await sheet.getByLabel('Person', { exact: true }).selectOption('rachel-norman-reed');
  await sheet.getByLabel('Date', { exact: true }).fill('1919-06-01');
  await sheet.getByRole('button', { name: 'Save and replay' }).click();
  await expect(page.getByText(/· Edited family/).first()).toBeVisible();
  await page.evaluate(() => { location.hash = '#/judge'; });
  await query.fill("MATCH (p:Person {id: 'mollie-nunnally'}) RETURN p.name AS name");
  await run.click();
  await expect(status).toHaveText(/^No rows\. This graph holds one family, Reed v\. Norman \(.+\) · Edited family\.$/);
});

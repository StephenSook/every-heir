import { readFileSync, statSync } from 'node:fs';
import { execFileSync } from 'node:child_process';
import { expect, test } from '@playwright/test';
import type { WorkerRequest, WorkerResponse } from '../../src/engine/protocol';
import { parseExport } from '../../src/engine/verify';
import { expectAccessibleFromTop, expectReady } from './privacy';
import { visualLines } from './text-lines';

test('each_row_literal_is_in_claims_block', async ({ page }, testInfo) => {
  const readme = readFileSync(new URL('../../README.md', import.meta.url), 'utf8');
  const claims = readme.split('<!-- WEB-CLAIMS:START -->')[1]?.split('<!-- WEB-CLAIMS:END -->')[0] ?? '';
  const sources = [
    'web/src/engine/relate.worker.ts', 'web/src/engine/queries.ts', 'cypher/store_constraints.cypher', 'README.md',
  ].map((file) => readFileSync(new URL(`../../../${file}`, import.meta.url), 'utf8'));
  expect(sources[0]).toContain("from '@relate/relate-wasm'");
  expect(sources[1]).toContain('cypher/*.cypher');
  expect(sources[2]).toContain('SHOW CONSTRAINTS');
  expect(sources[3]).toContain('results/held-out-sealed.json');
  const root = new URL('../../../', import.meta.url);
  const evidence = execFileSync('uv', ['run', '--frozen', 'python', '-I', 'web/scripts/store-evidence.py'], {
    cwd: root, encoding: 'utf8',
  });
  expect(readFileSync(new URL('web/src/evidence/store.json', root), 'utf8')).toBe(evidence);
  const { constraints } = JSON.parse(evidence) as { constraints: number };
  expect(constraints).toBeGreaterThan(0);
  const labels = ['Embedded WASM', 'Shared cypher/ files', 'Ontology', 'Sealed court check'];
  await page.goto('./');
  await expectReady(page);
  const hood = page.getByRole('region', { name: 'Under the hood' });
  await hood.getByText('Under the hood', { exact: true }).click();
  const rows = hood.locator('[data-hood-row]');
  await expect(rows).toHaveCount(labels.length);
  for (const [index, label] of labels.entries()) {
    expect(claims).toContain(label);
    const row = rows.nth(index);
    await expect(row.locator('summary')).toHaveText(label === 'Ontology' ? `Ontology: ${constraints} constraints` : label);
    await expect(row.locator('p')).toBeHidden();
    const detail = await row.locator('p').textContent();
    expect(detail?.trim()).toBeTruthy();
    expect(claims).toContain(detail!);
    await row.locator('summary').click();
    await expect(row.locator('p')).toBeVisible();
  }
  // Opening the rows scrolls the page; the check reads it from the top.
  await expectAccessibleFromTop(page, testInfo);

  await page.getByRole('button', { name: 'Menu', exact: true }).click();
  await page.getByRole('dialog', { name: 'Menu' }).getByRole('button', { name: 'Under the hood' }).click();
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('For judges');
  await expect(hood.locator('[data-hood-row]').first()).toBeVisible();
});

test('live_counts_match_the_graph', async ({ page }) => {
  const read = (file: string) => readFileSync(new URL(`../../../${file}`, import.meta.url), 'utf8');
  const { facts, deaths } = parseExport(read('data/export/reed-v-norman.json'));
  const rules = parseExport(read('data/export/rules-only.json')).store!;
  const { constraints } = JSON.parse(read('web/src/evidence/store.json')) as { constraints: number };
  const settled = deaths.filter(({ settled }) => settled);
  const eras = new Set(settled.map(({ era }) => era));
  const courtQuotes = rules.relationships.filter(({ type, start }) => type === 'QUOTES' && eras.has(start));
  // Court replay loads the rules it uses. Edit replay loads the full rule book and adds one Person.
  const familyNodes = facts.people.length + new Set(facts.held.map(({ tract }) => tract)).size;
  const courtNodes = familyNodes + eras.size + courtQuotes.length;
  const courtRelationships = facts.child_of.length + facts.married.length + facts.died_with.length + facts.held.length
    + settled.reduce((count, { shares }) => count + 1 + shares.length, 0) + courtQuotes.length;
  const editedNodes = familyNodes + rules.nodes.length + 1;

  await page.addInitScript(() => {
    const traffic = { requests: 0, replies: [] as Extract<WorkerResponse, { kind: 'hood' }>[] };
    const BaseWorker = window.Worker;
    window.Worker = class extends BaseWorker {
      constructor(url: string | URL, options?: WorkerOptions) {
        super(url, options);
        this.addEventListener('message', ({ data }: MessageEvent<WorkerResponse>) => {
          if (data.kind === 'hood') traffic.replies.push(data);
        });
      }
      postMessage(message: WorkerRequest, transfer?: Transferable[] | StructuredSerializeOptions) {
        if (message.kind === 'hood') traffic.requests++;
        if (Array.isArray(transfer)) super.postMessage(message, transfer);
        else super.postMessage(message, transfer);
      }
    };
    Object.assign(window, { hoodTraffic: traffic });
  });
  const traffic = () => page.evaluate(() => (window as unknown as { hoodTraffic: {
    requests: number; replies: Extract<WorkerResponse, { kind: 'hood' }>[];
  } }).hoodTraffic);

  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.goto('./');
  await expectReady(page);
  expect((await traffic()).requests).toBe(0);
  const hood = page.getByRole('region', { name: 'Under the hood' });
  const summary = hood.getByText('Under the hood', { exact: true });
  await summary.focus();
  await summary.press('Enter');
  await expect(summary).toBeFocused();
  const live = hood.locator('.hood-live').filter({ has: page.getByRole('heading', { name: 'Live in this tab', exact: true }) });
  const nodes = live.locator('[data-hood-count="nodes"]');
  const relationships = live.locator('[data-hood-count="relationships"]');
  const queryMs = live.locator('[data-hood-query-ms]');
  const expectQueryTime = async () => {
    const engine = await page.locator('#engine-status').getByRole('status').innerText();
    const ms = engine.match(/(\d+\.\d ms)/)?.[1];
    expect(ms).toBeTruthy();
    await expect(queryMs).toHaveText(ms!);
  };

  // The constraint count is the rules store's, not this graph's, and the timer covers the whole
  // read in the worker (holdings, unclear dates and paths), so the labels say so.
  await expect(live.locator('dt')).toHaveText(['Nodes', 'Relationships', 'Rules store constraints',
    'Last read of holdings, unclear dates and paths']);
  await expect(nodes).toHaveText(String(courtNodes));
  await expect(relationships).toHaveText(String(courtRelationships));
  // Each count is split into the family and the rule book, so the jump an edit makes reads as the
  // rule book loading, not 56 new people.
  const nodeSplit = live.locator('[data-hood-split="nodes"]');
  const relationshipSplit = live.locator('[data-hood-split="relationships"]');
  const courtRuleNodes = eras.size + courtQuotes.length;
  await expect(nodeSplit).toHaveText(`${familyNodes} family, ${courtRuleNodes} rule book`);
  await expect(relationshipSplit).toHaveText(`${courtRelationships - courtQuotes.length} family, ${courtQuotes.length} rule book`);
  await expect(live.locator('[data-hood-note]')).toHaveText(
    'A court family loads only the rule eras its deaths use. An edit or your own family loads every era, as the committed store does.');
  await expect(live.locator('[data-hood-count="constraints"]')).toHaveText(String(constraints));
  await expectQueryTime();
  const initial = await traffic();
  expect(initial.requests).toBe(1);
  expect(initial.replies).toHaveLength(1);
  expect(initial.replies[0]).toMatchObject({ nodes: courtNodes, relationships: courtRelationships, constraints });
  const [{ tract, plan, rows }] = initial.replies[0].plans;
  const rootOperator = plan.root?.operator;
  expect(rootOperator).toEqual(expect.any(String));
  expect(rows).toBe(await page.locator('.land-owners [data-owner]').count());
  const planText = live.locator('pre');
  await expect(planText).toHaveCount(1);
  await expect(planText).toBeVisible();
  await expect(live.getByText(`PROFILE of the bundled holdings query for ${tract} on ${initial.replies[0].asof} (all owners): ${rows} rows`)).toBeVisible();
  await expect(live.getByText('Times change from run to run.', { exact: true })).toBeVisible();
  // The same table as the README block for everyheir explain.
  const readmeBlock = read('docs/try-it.md').split("### Relate's plan for the holdings query")[1].split('```text\n')[1];
  const readmeHeader = readmeBlock.split('\n').find((line) => line.startsWith('Operator '));
  const lines = (await planText.innerText()).split('\n');
  expect(lines[0]).toBe(readmeHeader);
  expect(lines[1].split(/\s+/)[0]).toBe(rootOperator);
  expect(lines.at(-1)).toMatch(/^Total DB hits \d+, elapsed \d+\.\d{3} ms$/);

  await live.getByText('Query plan from Relate', { exact: true }).click();
  await expect(planText).toBeHidden();

  const slider = page.getByRole('slider', { name: /Year/ });
  const year = Number(await slider.inputValue());
  await slider.press('ArrowLeft');
  await expect(slider).toHaveValue(String(year - 1));
  await expectQueryTime();
  expect((await traffic()).requests).toBe(1);
  await expect(planText).toBeHidden();

  await page.getByRole('button', { name: 'Add a late heir', exact: true }).click();
  await page.getByRole('dialog', { name: 'Add a late heir' }).getByRole('button', { name: 'Yes', exact: true }).click();
  await expect(page.getByRole('heading', { level: 1 })).toContainText('9 owners');
  await expect(nodes).toHaveText(String(editedNodes));
  expect((await traffic()).replies[1].nodes - initial.replies[0].nodes).toBe(editedNodes - courtNodes);
  // One more family node: the late heir. The rest of the jump is the whole rule book.
  await expect(nodeSplit).toHaveText(`${familyNodes + 1} family, ${rules.nodes.length} rule book`);
  await expect(relationshipSplit).toHaveText(new RegExp(`^\\d+ family, ${rules.relationships.length} rule book$`));
  await expectQueryTime();
  expect((await traffic()).requests).toBe(2);
  await expect(planText).toHaveCount(1);
  await expect(planText).toBeHidden();

  await page.getByRole('button', { name: 'Undo edit' }).click();
  await expect(nodes).toHaveText(String(courtNodes));
  await expect(relationships).toHaveText(String(courtRelationships));
  await expect(nodeSplit).toHaveText(`${familyNodes} family, ${courtRuleNodes} rule book`);
  await expectQueryTime();
  expect((await traffic()).requests).toBe(3);

  await page.getByRole('button', { name: 'Menu', exact: true }).click();
  await page.getByRole('dialog', { name: 'Menu' }).getByRole('button', { name: 'Under the hood' }).click();
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('For judges');
  await expect(nodes).toHaveText(String(courtNodes));
  await expectQueryTime();
});

test('live_counts_match_the_private_graph', async ({ page }) => {
  const rulesExport = readFileSync(new URL('../../../data/export/rules-only.json', import.meta.url), 'utf8');
  const rules = parseExport(rulesExport).store!;

  await page.goto('./');
  await expectReady(page);
  await page.getByRole('button', { name: 'Start your own family', exact: true }).click();
  await page.getByRole('button', { name: 'Try the 1899 court death' }).click();
  await page.getByRole('combobox', { name: "Widow's election" }).selectOption({ label: "Child's part" });
  await page.getByRole('button', { name: 'Work out shares' }).click();
  await expect(page.getByRole('button', { name: 'Back to court family' })).toBeVisible();

  const hood = page.getByRole('region', { name: 'Under the hood' });
  await hood.getByText('Under the hood', { exact: true }).click();
  const live = hood.locator('.hood-live').filter({ has: page.getByRole('heading', { name: 'Live in this tab', exact: true }) });
  // The example adds three people and one tract to the full rule book.
  await expect(live.locator('[data-hood-count="nodes"]')).toHaveText(String(rules.nodes.length + 4));
  // It adds one holding, one marriage, one child link, one settlement and two transfers.
  await expect(live.locator('[data-hood-count="relationships"]')).toHaveText(String(rules.relationships.length + 6));
  await expect(live.locator('[data-hood-split="nodes"]')).toHaveText(`4 family, ${rules.nodes.length} rule book`);
  await expect(live.locator('[data-hood-split="relationships"]')).toHaveText(`6 family, ${rules.relationships.length} rule book`);
});

test('hood_shows_the_live_plan_before_counts_and_linked_sources', async ({ page }, testInfo) => {
  const root = new URL('../../../', import.meta.url);
  const paths = ['web/package.json', 'cypher/holdings.cypher', 'cypher/store_constraints.cypher', 'results/held-out-sealed.json'];
  const { dependencies } = JSON.parse(readFileSync(new URL('web/package.json', root), 'utf8')) as {
    dependencies: Record<string, string>;
  };

  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.goto('./#/');
  await expectReady(page);
  const hood = page.getByRole('region', { name: 'Under the hood' });
  const band = hood.locator(':scope > details');
  await expect(band).toHaveJSProperty('open', false);
  await band.getByText('Under the hood', { exact: true }).click();
  const plan = hood.locator('.hood-live details');
  const counts = hood.locator('.hood-live dl');
  const rows = hood.locator('[data-hood-row]');
  await expect(plan.locator('summary')).toHaveText('Query plan from Relate');
  await expect(plan).toHaveJSProperty('open', true);
  await expect(plan.locator('pre')).toBeVisible();
  await expect(counts).toBeVisible();
  await expect(rows).toHaveCount(paths.length);
  const order = await plan.or(counts).or(rows).evaluateAll((blocks) => blocks.map((block) => block.tagName));
  expect(order).toEqual(['DETAILS', 'DL', 'DETAILS', 'DETAILS', 'DETAILS', 'DETAILS']);

  for (const [index, path] of paths.entries()) {
    const row = rows.nth(index);
    await row.locator('summary').click();
    await expect(row.getByRole('link')).toHaveCount(1);
    const link = row.getByRole('link', { name: path, exact: true });
    await expect(link).toBeVisible();
    await expect(link).toHaveAttribute('href', `https://github.com/StephenSook/every-heir/blob/main/${path}`);
    expect(statSync(new URL(path, root)).isFile()).toBe(true);
    const lines = await visualLines(link);
    expect(lines.join('')).toBe(await link.textContent());
    // A path that needs two lines breaks after a slash, never before its last letters.
    for (const line of lines.slice(0, -1)) expect(line.endsWith('/'), lines.join(' | ')).toBe(true);
  }

  await expect(rows.first().locator('code')).toHaveText(`@relate/relate-wasm@${dependencies['@relate/relate-wasm']}`);
  const query = hood.getByRole('region', { name: 'cypher/holdings.cypher' });
  await expect(query).toBeVisible();
  await expect(query).toHaveAttribute('tabindex', '0');
  expect(await query.textContent()).toBe(readFileSync(new URL('cypher/holdings.cypher', root), 'utf8').trim());
  expect(await query.evaluate((pre) => {
    pre.scrollTop = pre.scrollHeight;
    return pre.scrollTop;
  })).toBeGreaterThan(0);
  await expectAccessibleFromTop(page, testInfo);
});

test('hood_query_plan_scrolls_sideways_on_a_phone', async ({ page }) => {
  test.skip((page.viewportSize()?.width ?? 0) >= 900, 'The plan fits a desktop column.');
  await page.goto('./');
  await expectReady(page);
  const hood = page.getByRole('region', { name: 'Under the hood' });
  await hood.getByText('Under the hood', { exact: true }).click();
  const live = hood.locator('.hood-live').filter({ has: page.getByRole('heading', { name: 'Live in this tab', exact: true }) });
  const plan = live.locator('pre');
  await expect(plan).toBeVisible();
  const box = await plan.evaluate((pre) => {
    const wider = pre.scrollWidth > pre.clientWidth;
    pre.scrollLeft = pre.scrollWidth;
    return { wider, scrolled: pre.scrollLeft > 0, right: pre.getBoundingClientRect().right,
      page: document.documentElement.clientWidth, focusable: pre.tabIndex === 0 };
  });
  // The plan's last column is reached by scrolling the plan, by touch or keyboard, inside the page.
  expect(box).toEqual({ wider: true, scrolled: true, right: expect.any(Number), page: expect.any(Number), focusable: true });
  // Within 1 px: the plan's right edge is a subpixel, the page width a whole pixel.
  expect(box.right).toBeLessThanOrEqual(box.page + 1);
  await expect(plan).toContainText('DB hits');
});

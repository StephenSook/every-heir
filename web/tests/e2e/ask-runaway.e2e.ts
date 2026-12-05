import { expect, test, type Page } from '@playwright/test';
import { expectAccessibleFromTop, expectReady } from './privacy';

// Two read-only queries that can run for a long time on the land graph: an unbounded
// variable-length path count, and a four-way cartesian count over every node. The Ask box must
// either answer or say plainly that it stopped within 10 s, and a simple query must work after.
// Each with the one alert it may end on instead of an answer: the guard's refusal, or the time limit.
const heavy = [
  { statement: 'MATCH p = (a)-[*]-(b) RETURN count(p) AS paths', alert: 'Add an upper bound, like [*..6].' },
  { statement: 'MATCH (a), (b), (c), (d) RETURN count(*) AS rows', alert: 'That query took longer than 8 seconds, so I stopped it.' },
];

for (const { statement, alert } of heavy) {
  test(`a heavy query answers or stops within 10 s, then a simple one runs: ${statement}`, async ({ page }) => {
    await page.goto('./#/judge');
    await expectReady(page);
    const ask = page.getByRole('region', { name: 'Ask the graph', exact: true });
    const query = ask.getByRole('textbox', { name: 'Cypher query', exact: true });
    const run = ask.getByRole('button', { name: 'Run', exact: true });
    const results = ask.getByRole('region', { name: 'Results', exact: true });
    const status = results.getByRole('status');

    await query.fill(statement);
    const started = Date.now();
    await run.click();
    const answered = status.filter({ hasText: /rows? shown\.|^No rows\.$/ });
    await expect(answered.or(results.getByRole('alert'))).toBeVisible({ timeout: 10_000 });
    const took = Date.now() - started;
    // The answer is to the query typed here, not to a question the box loaded over it: the box still
    // holds it, and a table has the one column the query names.
    await expect(query).toHaveValue(statement);
    if (await answered.isVisible()) {
      await expect(results.getByRole('columnheader')).toHaveText([statement.match(/ AS (\w+)$/)![1]]);
    } else {
      await expect(results.getByRole('alert')).toContainText(alert);
    }
    const said = (await results.innerText()).replace(/\s+/g, ' ').slice(0, 200);
    // The time and what the page said, for the record.
    test.info().annotations.push({ type: 'ask-runaway', description: `${took} ms: ${said}` });
    console.log(`[ask-runaway] ${statement} -> ${took} ms: ${said}`);

    await query.fill('MATCH (p:Person) RETURN count(p) AS people');
    await run.click();
    await expect(status).toHaveText('1 row shown.', { timeout: 10_000 });
    await expect(results.getByRole('cell').first()).toHaveText(/^\d+$/);
  });
}

// Twenty-one nodes seven ways over is about 1.8 billion rows: far past the time limit.
const slow = 'MATCH (a), (b), (c), (d), (e), (f), (g) RETURN count(*) AS rows';

async function openAsk(page: Page) {
  await page.goto('./#/judge');
  await expectReady(page);
  const ask = page.getByRole('region', { name: 'Ask the graph', exact: true });
  const results = ask.getByRole('region', { name: 'Results', exact: true });
  return {
    query: ask.getByRole('textbox', { name: 'Cypher query', exact: true }),
    run: ask.getByRole('button', { name: 'Run', exact: true }),
    stop: ask.getByRole('button', { name: 'Stop', exact: true }),
    results,
    status: results.getByRole('status'),
  };
}

async function simpleQueryRuns({ query, run, status, results }: Awaited<ReturnType<typeof openAsk>>) {
  await query.fill('MATCH (p:Person) RETURN count(p) AS people');
  await run.click();
  await expect(status).toHaveText('1 row shown.', { timeout: 10_000 });
  await expect(results.getByRole('cell').first()).toHaveText(/^\d+$/);
}

test('a path with no upper bound is refused at once with the fix', async ({ page }) => {
  const box = await openAsk(page);
  await box.query.fill('MATCH p = (a)-[*]-(b) RETURN count(p) AS paths');
  await box.run.click();
  await expect(box.results.getByRole('alert')).toContainText('Add an upper bound, like [*..6].', { timeout: 2_000 });
  await simpleQueryRuns(box);
});

test('a query past the time limit is stopped and the graph is ready again without a reload', async ({ page }) => {
  const box = await openAsk(page);
  await box.query.fill(slow);
  const started = Date.now();
  await box.run.click();
  await expect(box.status).toHaveText('Running query.');
  // The time limit is 8 s. A worker that stops the engine first is started again too.
  await expect(box.results.getByRole('alert')).toContainText('The graph is ready again.', { timeout: 20_000 });
  console.log(`[ask-runaway] time limit -> ${Date.now() - started} ms: ${await box.results.getByRole('alert').innerText()}`);
  await simpleQueryRuns(box);
});

test('Stop ends a running query and the graph is ready again', async ({ page }, testInfo) => {
  const box = await openAsk(page);
  await box.query.fill(slow);
  await box.run.click();
  await expect(box.status).toHaveText('Running query.');
  await box.stop.click();
  await expect(box.results.getByRole('alert')).toHaveText('You stopped that query. The graph is ready again.', { timeout: 10_000 });
  await expect(box.stop).toHaveCount(0);
  await expectAccessibleFromTop(page, testInfo);
  await simpleQueryRuns(box);
});

test('a query typed before the opening question loads is the one that runs', async ({ page }) => {
  // The box opens by loading its first question. Text put in the box as soon as it appears, before
  // that question starts loading, must stay and be what Run sends. A MutationObserver types it the
  // moment the box is drawn, ahead of anything the page schedules after that.
  const typed = 'MATCH p = (a)-[*]-(b) RETURN count(p) AS paths';
  await page.addInitScript((text) => {
    const observer = new MutationObserver(() => {
      const box = document.querySelector<HTMLTextAreaElement>('.ask-graph textarea');
      if (!box) return;
      observer.disconnect();
      box.value = text;
      box.dispatchEvent(new Event('input', { bubbles: true }));
    });
    observer.observe(document, { childList: true, subtree: true });
  }, typed);
  const box = await openAsk(page);
  await expect(box.query).toHaveValue(typed);
  await box.run.click();
  await expect(box.results.getByRole('alert')).toContainText('Add an upper bound, like [*..6].', { timeout: 5_000 });
  await expect(box.query).toHaveValue(typed);
});

test('a question picked before the opening question loads is the one that loads and runs', async ({ page }) => {
  // As above, for a preset button clicked the moment the box is drawn.
  await page.addInitScript(() => {
    const observer = new MutationObserver(() => {
      const button = [...document.querySelectorAll<HTMLButtonElement>('.ask-presets button')]
        .find(({ textContent }) => textContent === 'Which Relate version is the store running on?');
      if (!button) return;
      observer.disconnect();
      button.click();
    });
    observer.observe(document, { childList: true, subtree: true });
  });
  const box = await openAsk(page);
  await expect(box.status).toHaveText('1 row shown.', { timeout: 10_000 });
  await expect(box.query).toHaveValue(/dbms\.components\(\)/);
});

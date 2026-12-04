import { expect, test } from '@playwright/test';
import { expectReady } from './privacy';

// Two read-only queries that can run for a long time on the land graph: an unbounded
// variable-length path count, and a four-way cartesian count over every node. The Ask box must
// either answer or say plainly that it stopped within 10 s, and a simple query must work after.
const heavy = [
  'MATCH p = (a)-[*]-(b) RETURN count(p) AS paths',
  'MATCH (a), (b), (c), (d) RETURN count(*) AS rows',
];

for (const statement of heavy) {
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

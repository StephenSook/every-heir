import { expect, test } from '@playwright/test';
import { expectReady } from './privacy';

// Stop names its run. A run still waiting behind another read (here a land read the test holds back)
// stops at once and never reaches the worker, so it can't run after Stop.
test('Stop ends a query still waiting behind another read, before the worker gets it', async ({ page }) => {
  await page.addInitScript(() => {
    const flags = window as unknown as { holdReads?: boolean; asked: string[] };
    flags.asked = [];
    const BaseWorker = window.Worker;
    window.Worker = class extends BaseWorker {
      postMessage(message: { kind?: string; statement?: string }, transfer?: Transferable[] | StructuredSerializeOptions) {
        const post = () => Array.isArray(transfer) ? super.postMessage(message, transfer) : super.postMessage(message, transfer);
        if (message?.kind === 'ask') flags.asked.push(message.statement ?? '');
        if (message?.kind === 'holdings' && flags.holdReads) {
          setTimeout(() => {
            (flags as unknown as { released: boolean }).released = true;
            post();
          }, 3000);
        } else post();
      }
    };
  });
  await page.goto('./#/judge');
  await expectReady(page);
  const ask = page.getByRole('region', { name: 'Ask the graph', exact: true });
  const status = ask.getByRole('region', { name: 'Results', exact: true }).getByRole('status');
  await expect(status).toHaveText(/rows? shown\.$/);
  // A new date: the land reads its owners, and the test holds that read for 3 s.
  await page.evaluate(() => {
    (window as unknown as { holdReads: boolean }).holdReads = true;
    location.hash = '#/judge?asof=1919-12-31';
  });
  const statement = "RETURN 'waits behind the land' AS note";
  await ask.getByRole('textbox', { name: 'Cypher query', exact: true }).fill(statement);
  await ask.getByRole('button', { name: 'Run', exact: true }).click();
  await expect(status).toHaveText('Running query.');
  const started = Date.now();
  await ask.getByRole('button', { name: 'Stop', exact: true }).click();
  await expect(ask.getByRole('alert')).toHaveText('You stopped that query. The graph is ready again.');
  // At once, not when the held read ends.
  expect(Date.now() - started).toBeLessThan(2500);
  // The held read goes on, and the next run goes through after it.
  await expect.poll(() => page.evaluate(() => (window as unknown as { released?: boolean }).released), { timeout: 10_000 }).toBe(true);
  await page.evaluate(() => { (window as unknown as { holdReads: boolean }).holdReads = false; });
  const next = "RETURN 'runs after the land' AS note";
  await ask.getByRole('textbox', { name: 'Cypher query', exact: true }).fill(next);
  await ask.getByRole('button', { name: 'Run', exact: true }).click();
  await expect(status).toHaveText('1 row shown.');
  // The stopped query never reached the worker, before the next one or after.
  const asked = await page.evaluate(() => (window as unknown as { asked: string[] }).asked);
  expect(asked).toContain(next);
  expect(asked).not.toContain(statement);
});

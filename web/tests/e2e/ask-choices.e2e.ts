import { expect, test, type Page } from '@playwright/test';
import { expectAccessibleFromTop, expectReady } from './privacy';

async function openAsk(page: Page, family?: string) {
  if (family) {
    await page.goto(`./#/?family=${family}`);
    await expectReady(page);
    await page.evaluate(() => { location.hash = '#/judge'; });
  } else {
    await page.goto('./#/judge');
    await expectReady(page);
  }
  const ask = page.getByRole('region', { name: 'Ask the graph', exact: true });
  const results = ask.getByRole('region', { name: 'Results', exact: true });
  await expect(results.getByRole('status')).toHaveText(/rows? shown\.$/);
  return { ask, results, presets: ask.getByRole('list', { name: 'Preset questions' }).getByRole('button') };
}

// The question in the box shows pressed, by aria-pressed and by its look, and only that one.
test('the question in the box shows pressed, and typing over its query lets it go', async ({ page }, testInfo) => {
  const { ask, presets } = await openAsk(page);
  await expect(presets).toHaveCount(10);
  const first = presets.nth(0);
  const deaths = ask.getByRole('button', { name: /^Which deaths are on record/ });
  // The box opens with the first question, so it starts pressed.
  await expect(first).toHaveAttribute('aria-pressed', 'true');
  await expect(deaths).toHaveAttribute('aria-pressed', 'false');
  const look = (button: typeof first) => button.evaluate((element) => {
    const style = getComputedStyle(element);
    return `${style.backgroundColor} ${style.color} ${style.boxShadow}`;
  });
  const pressedLook = await look(first);
  const plainLook = await look(deaths);
  expect(pressedLook).not.toBe(plainLook);

  await deaths.click();
  await expect(deaths).toHaveAttribute('aria-pressed', 'true');
  await expect(ask.locator('.ask-presets [aria-pressed="true"]')).toHaveCount(1);
  await expect(first).toHaveAttribute('aria-pressed', 'false');
  await expect.poll(() => look(deaths)).toBe(pressedLook);
  await expect.poll(() => look(first)).toBe(plainLook);
  await expectAccessibleFromTop(page, testInfo);

  // A query typed over is no longer the question, so none shows pressed.
  await ask.getByRole('textbox', { name: 'Cypher query', exact: true }).fill('RETURN 1 AS one');
  await expect(ask.locator('.ask-presets [aria-pressed="true"]')).toHaveCount(0);
});

// $x is a person: the box offers the family's people by name, and the query still reads the id.
test('a person parameter is picked by name, and the query gets the id', async ({ page }, testInfo) => {
  const { ask, results } = await openAsk(page);
  await ask.getByRole('button', { name: /^Was the person who died married/ }).click();
  const person = ask.getByRole('combobox', { name: '$x', exact: true });
  // Reed opens on J. J. Reed, by name, and no field asks for an id.
  await expect(person).toHaveValue('jj-reed');
  await expect(person.locator('option:checked')).toHaveText('J. J. Reed');
  await expect(ask.getByRole('textbox', { name: '$x', exact: true })).toHaveCount(0);
  const names = await person.locator('option').allTextContents();
  expect(names[0]).toBe('Choose a person');
  expect(names).toContain('Rachel Norman Reed');
  expect(names.some((name) => /^[a-z0-9]+(?:-[a-z0-9]+)+$/.test(name))).toBe(false);
  await expect(results.getByRole('row').filter({ hasText: 'Rachel Norman Reed' })).toHaveCount(1);
  const box = (await person.boundingBox())!;
  // Rounded to a hundredth: Firefox can measure a 44 px min-height as 43.99997.
  expect(Math.round(box.height * 100) / 100).toBeGreaterThanOrEqual(44);

  await person.selectOption({ label: 'Rachel Norman Reed' });
  await ask.getByRole('button', { name: 'Run', exact: true }).click();
  // Rachel's one spouse in the record is J. J. Reed.
  const rows = results.getByRole('table', { name: 'Results' }).locator('tbody tr');
  await expect(rows).toHaveCount(1);
  await expect(rows.first()).toContainText('J. J. Reed');
  await expectAccessibleFromTop(page, testInfo);
});

// The deaths question's settled false reads in words: who held nothing, who stopped, and whose share
// waits behind a stop.
test("a death's settled false says why in plain words", async ({ page }) => {
  const reed = await openAsk(page);
  await reed.ask.getByRole('button', { name: /^Which deaths are on record/ }).click();
  const row = (name: string) => reed.results.getByRole('row').filter({ hasText: name });
  await expect(row('Elizabeth Norman Reed').locator('[data-settled-why]'))
    .toHaveText('false. Held no share when they died, so there was nothing to settle.');
  await expect(row('J. J. Reed').getByRole('cell').last()).toHaveText('true');

  const payton = await openAsk(page, 'payton-v-johnson');
  await payton.ask.getByRole('button', { name: /^Which deaths are on record/ }).click();
  const paytonRow = (name: string) => payton.results.getByRole('row').filter({ has: page.getByRole('cell', { name, exact: true }) });
  await expect(paytonRow('James Payton, Sr.').locator('[data-settled-why]'))
    .toHaveText("false. Stopped: the record can't settle this death. The land says why.");
  await expect(paytonRow('Rena Payton').locator('[data-settled-why]'))
    .toHaveText('false. Held no share in this graph when they died. A death before theirs is stopped, and settling it could change that.');
  // Each words cell wraps inside the table, not across the page.
  const words = paytonRow('Rena Payton').locator('[data-settled-why] .ask-cell-prose');
  expect((await words.boundingBox())!.width).toBeLessThanOrEqual(24 * 16 + 1);
  expect((await words.boundingBox())!.height).toBeGreaterThan(30);
});

// The words belong to the deaths question as loaded. A typed query with the same columns, or the
// deaths query edited by hand, shows the graph's own value and nothing more.
test("a typed or edited query's settled false stays a plain false", async ({ page }) => {
  const { ask, results } = await openAsk(page);
  const query = ask.getByRole('textbox', { name: 'Cypher query', exact: true });
  const run = ask.getByRole('button', { name: 'Run', exact: true });
  await query.fill("RETURN 'elizabeth-norman-reed' AS id, false AS settled");
  await run.click();
  await expect(results.getByRole('status')).toHaveText('1 row shown.');
  await expect(results.getByRole('cell').last()).toHaveText('false');
  await expect(results.locator('[data-settled-why]')).toHaveCount(0);

  await ask.getByRole('button', { name: /^Which deaths are on record/ }).click();
  const elizabeth = results.getByRole('row').filter({ hasText: 'Elizabeth Norman Reed' });
  await expect(elizabeth.locator('[data-settled-why]')).toHaveText('false. Held no share when they died, so there was nothing to settle.');
  // The same query with one more line is typed by hand.
  await query.fill(`${await query.inputValue()}\n`);
  await run.click();
  await expect(elizabeth.getByRole('cell').last()).toHaveText('false');
  await expect(results.locator('[data-settled-why]')).toHaveCount(0);
});

// $x is a picker only while a preset that reads it as a person is in the box as loaded.
test('a hand-written $x is a text field, and editing a preset turns its picker back into one', async ({ page }) => {
  const { ask } = await openAsk(page);
  const query = ask.getByRole('textbox', { name: 'Cypher query', exact: true });
  await query.fill('RETURN $x AS value');
  await expect(ask.getByRole('textbox', { name: '$x', exact: true })).toBeVisible();
  await expect(ask.getByRole('combobox', { name: '$x', exact: true })).toHaveCount(0);

  await ask.getByRole('button', { name: /^Was the person who died married/ }).click();
  const picker = ask.getByRole('combobox', { name: '$x', exact: true });
  await expect(picker).toHaveValue('jj-reed');
  await query.fill(`${await query.inputValue()}\n`);
  await expect(picker).toHaveCount(0);
  // The id it held stays, now as text.
  await expect(ask.getByRole('textbox', { name: '$x', exact: true })).toHaveValue('jj-reed');
});

// A slow run holds the picker still, so the rows under it are always for the person it shows.
test('the person picker is held while a question runs', async ({ page }) => {
  await page.addInitScript(() => {
    const BaseWorker = window.Worker;
    window.Worker = class extends BaseWorker {
      postMessage(message: { kind?: string }, transfer?: Transferable[] | StructuredSerializeOptions) {
        const post = () => Array.isArray(transfer) ? super.postMessage(message, transfer) : super.postMessage(message, transfer);
        if (message?.kind === 'ask') setTimeout(post, 1500);
        else post();
      }
    };
  });
  const { ask, results } = await openAsk(page);
  await ask.getByRole('button', { name: /^Was the person who died married/ }).click();
  const picker = ask.getByRole('combobox', { name: '$x', exact: true });
  await expect(results.getByRole('status')).toHaveText('Running query.');
  await expect(picker).toBeDisabled();
  await expect(picker).toHaveValue('jj-reed');
  // J. J. Reed's spouse, under J. J. Reed.
  const rows = results.getByRole('table', { name: 'Results' }).locator('tbody tr');
  await expect(rows).toHaveCount(1);
  await expect(rows.first()).toContainText('Rachel Norman Reed');
  await expect(picker).toBeEnabled();
  await picker.selectOption({ label: 'Rachel Norman Reed' });
  await expect(rows).toHaveCount(0);
  await ask.getByRole('button', { name: 'Run', exact: true }).click();
  await expect(picker).toBeDisabled();
  await expect(rows.first()).toContainText('J. J. Reed');
  await expect(picker).toHaveValue('rachel-norman-reed');
});

// A question that failed to load is not the one in the box, so it doesn't show pressed.
test('a question that fails to load does not show pressed', async ({ page }) => {
  await page.addInitScript(() => {
    const BaseWorker = window.Worker;
    window.Worker = class extends BaseWorker {
      postMessage(message: { kind?: string; file?: string }, transfer?: Transferable[] | StructuredSerializeOptions) {
        const sent = message?.kind === 'ask_preset' && message.file === 'deaths.cypher' ? { ...message, file: 'missing.cypher' } : message;
        if (Array.isArray(transfer)) super.postMessage(sent, transfer);
        else super.postMessage(sent, transfer);
      }
    };
  });
  const { ask, results, presets } = await openAsk(page);
  await expect(presets.nth(0)).toHaveAttribute('aria-pressed', 'true');
  await ask.getByRole('button', { name: /^Which deaths are on record/ }).click();
  await expect(results.getByRole('alert')).toBeVisible();
  await expect(ask.locator('.ask-presets [aria-pressed="true"]')).toHaveCount(0);
});

// On a phone a long name can't fit the closed picker: Bell's unnamed children differ only at the end,
// so the chosen name is written out under it.
test("a long chosen name is written out under the picker on a phone", async ({ page }) => {
  const { ask } = await openAsk(page, 'bell-v-carter');
  await ask.getByRole('button', { name: /^Which descendants could take a share of a death/ }).click();
  const picker = ask.getByRole('combobox', { name: '$x', exact: true });
  const name = 'one of the six children of Mary A. Carter (not named, 4 of 6)';
  await picker.selectOption({ label: name });
  const written = ask.locator('.ask-picked');
  if ((page.viewportSize()?.width ?? 0) < 900) {
    await expect(written).toHaveText(name);
    const box = (await written.boundingBox())!;
    expect(box.x + box.width).toBeLessThanOrEqual(page.viewportSize()!.width);
  } else {
    await expect(written).toBeHidden();
  }
  // The picker's name stays $x.
  await expect(picker).toHaveAccessibleName('$x');
});

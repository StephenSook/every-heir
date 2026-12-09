import { execFileSync } from 'node:child_process';
import { readdirSync, readFileSync } from 'node:fs';
import { expect, test } from '@playwright/test';
import { addChild } from './edit-fixture';
import { expectAccessible, expectReady } from './privacy';

test('totals_equal_evidence_json', async ({ page }, testInfo) => {
  const cwd = new URL('../../../', import.meta.url);
  const generated = execFileSync('uv', ['run', '--frozen', 'python', '-I', 'web/scripts/court-evidence.py'], { cwd, encoding: 'utf8' });
  expect(readFileSync(new URL('web/src/evidence/court.json', cwd), 'utf8')).toBe(generated);
  const cli = execFileSync('uv', ['run', '--frozen', 'everyheir', 'check-opinions'], { cwd, encoding: 'utf8' });
  const development = cli.indexOf('\ndevelopment set:') + 1;
  const summary = cli.slice(development);
  const sealed = summary.match(/Held-out test \([^\n]+: (\d+) of (\d+) court-decided figures matched, (\d+) mismatched, (\d+) refused/);
  const rerun = summary.match(/Rerun with the current engine[^\n]+the equal split matched (\d+) of (\d+)/);
  expect(development).toBeGreaterThan(0);
  expect(sealed).not.toBeNull();
  expect(rerun).not.toBeNull();
  const [, matched, total, wrong, refused] = sealed!;
  const [, equal, compared] = rerun!;
  const release = JSON.parse(readFileSync(new URL('results/check-opinions-release.json', cwd), 'utf8'));
  const dev = release.summary.development;

  await page.goto('./#/check');
  await expectReady(page);
  const main = page.getByRole('main');
  await expect(main.getByRole('heading', { level: 1 })).toHaveText('Court check');
  await expect(main.getByText(`${matched} of ${total} court figures matched.`)).toBeVisible();
  await expect(main.getByText(`${wrong} wrong. ${refused} refused with a reason.`)).toBeVisible();
  // The equal-split count is a baseline, named as one, from the rerun rather than the sealed record.
  await expect(main.locator('.court-baseline')).toHaveText(`An equal split among the descendants matched ${equal} of ${compared}, counted in the rerun after the seal.`);
  await expect(main.getByText(/^Equal split: /)).toHaveCount(0);
  await expect(main.getByText('Sealed means the engine answers were saved before the court answer file was added.')).toBeVisible();
  await expect(main.getByText(`${dev.decided_matched} of ${dev.decided_total} court figures matched.`)).toBeVisible();

  const disclosure = main.getByText('Last lines of everyheir check-opinions', { exact: true });
  // The command is set in the code font, which keeps lowercase, not in the capitals-only display font.
  const command = disclosure.locator('code', { hasText: 'everyheir check-opinions' });
  await expect(command).toHaveCSS('text-transform', 'none');
  await expect(command).toHaveCSS('font-family', /^"?Geist Mono"?,/);
  await expect(disclosure).toHaveCSS('font-family', /^"?Phudu"?,/);
  const output = main.locator('pre[data-court-output]');
  await expect(output).toHaveCount(1);
  await expect(output).toBeHidden();
  await disclosure.click();
  await expect(output).toBeVisible();
  expect(await output.textContent()).toBe(summary);
  await expect(output).toHaveCSS('font-family', /monospace/);
  const facts = JSON.parse(readFileSync(new URL('facts/FACTS.json', cwd), 'utf8')).facts;
  const fact = (key: string) => String(facts[`model_test.full.held_out.${key}`].value);
  await main.getByText('The same numbers as a table', { exact: true }).click();
  const modelTest = main.getByRole('table', { name: 'Answers the recorded facts support' });
  const of = (arm: string, top: string, bottom: string) => `${fact(`${arm}.${top}`)} of ${fact(`${arm}.${bottom}`)}`;
  const cells = (row: RegExp) => modelTest.getByRole('row', { name: row }).getByRole('cell');
  await expect(cells(/^Matched the court/)).toHaveText([of('A', 'decided_right', 'decided_total'), of('B', 'decided_right', 'decided_total')]);
  await expect(cells(/^Stopped where/))
    .toHaveText([of('A', 'open_refused', 'open_total'), of('B', 'open_refused', 'open_total')]);
  await expect(cells(/^Gave a figure/)).toHaveText([fact('A.stated_where_undecided'), fact('B.stated_where_undecided')]);
  const printed = `In ${fact('A.stated_where_undecided')} of the ${fact('A.open_total')} answers where the recorded`
    + " facts don't decide the share, Claude alone still printed a number";
  await expect(main.getByText(printed)).toBeVisible();
  // The engine refused every held-out answer the facts don't decide, as the README says.
  expect(fact('B.open_refused')).toBe(fact('B.open_total'));
  await expect(main.getByText(`the engine refused all ${fact('B.open_total')} times and named the missing fact.`)).toBeVisible();
  await expect(main.getByText("so they don't support any number and the right answer was to stop")).toBeVisible();
  // What was run, in words: each held-out family and Reed, five times per arm, from the fact sheet.
  const full = (key: string) => String(facts[`model_test.full.${key}`].value);
  const families = Number(facts['model_test.held_out.families'].value) + 1;
  expect(families * 2 * Number(full('runs_per_case'))).toBe(Number(full('runs')));
  const heldOut = Number(facts['model_test.held_out.families'].value);
  await expect(main.getByText(`What was run: Claude answered each of the ${families} court families: Reed v. Norman, kept apart,`
    + ` and the ${heldOut} held-out families with a figure a court decided, ${full('runs_per_case')} times`
    + ` alone and ${full('runs_per_case')} times with the graph: ${full('runs')} runs in all, for $${full('usd')} of API use.`))
    .toBeVisible();
  // Where the answer counts come from: each held-out figure, asked runs_per_case times per arm.
  const targets = Number(facts['model_test.held_out.targets'].value);
  expect(targets * Number(full('runs_per_case'))).toBe(Number(fact('A.total')));
  expect(Number(fact('A.open_total')) + Number(fact('A.decided_total'))).toBe(Number(fact('A.total')));
  await expect(main.locator('[data-model-test-counts]')).toHaveText(`Each arm answered the ${targets} figures a court decided in`
    + ` the ${heldOut} held-out families ${full('runs_per_case')} times: ${fact('A.total')} answers. In ${fact('A.open_total')} of`
    + ` them the recorded facts don't decide the share; in the other ${fact('A.decided_total')} they do.`);
  await expect(main.getByText('per case and arm')).toHaveCount(0);
  await expect(main.getByText('by assuming')).toHaveCount(0);
  await expect(main.getByText('Not run yet')).toHaveCount(0);
  await main.getByText('Compare court figures', { exact: true }).click();
  await expect(main.getByRole('table', { name: /Figures from Reed v\. Norman/ })).toBeVisible();
  await expectAccessible(page, testInfo);
});

test('model_test_leads_with_unsupported_figures', async ({ page }) => {
  type Arm = {
    decided_right: number;
    decided_total: number;
    open_refused: number;
    open_total: number;
    stated_where_undecided: number;
  };
  const { sets: { full } } = JSON.parse(
    readFileSync(new URL('../../src/evidence/model-test.json', import.meta.url), 'utf8'),
  ) as { sets: { full: { model: string; held_out: Record<'A' | 'B', Arm> } } };
  const facts = JSON.parse(readFileSync(new URL('../../../facts/FACTS.json', import.meta.url), 'utf8')).facts;

  await page.goto('./#/check');
  await expectReady(page);
  const modelTest = page.locator('[data-model-test]');
  await expect(modelTest.getByRole('heading', { level: 2 })).toHaveText('Model test');
  const cards = modelTest.getByRole('article');

  await expect(cards).toHaveCount(2);
  for (const [arm, heading] of [['A', 'Claude alone'], ['B', 'Claude with the graph']] as const) {
    const title = page.getByRole('heading', { name: heading, level: 3, exact: true });
    const card = cards.filter({ has: title });
    await expect(card).toBeVisible();
    await expect(card.getByText(full.model, { exact: true })).toBeVisible();

    const { decided_right, decided_total, open_refused, open_total, stated_where_undecided } = full.held_out[arm];
    const unsupportedLabel = "gave a figure the recorded facts don't support";
    const expected = [
      [String(stated_where_undecided), unsupportedLabel],
      [`${open_refused} of ${open_total}`, "stopped where the recorded facts don't decide"],
      [`${decided_right} of ${decided_total}`, 'matched the court where the recorded facts decide'],
    ];
    const lines = card.locator('p:has(strong)');
    const unsupportedCount = facts[`model_test.full.held_out.${arm}.stated_where_undecided`].value;
    await expect(lines.first()).toHaveText(`${unsupportedCount} ${unsupportedLabel}`);
    await expect(lines).toHaveText(expected.map(([number, words]) => `${number} ${words}`));
    const figureSizes: number[] = [];
    for (const [index, [number, words]] of expected.entries()) {
      const line = lines.nth(index);
      const figure = line.getByText(number, { exact: true });
      const label = line.getByText(words, { exact: true });
      await expect(figure).toBeVisible();
      await expect(label).toBeVisible();
      const [figureSize, labelSize] = await Promise.all([
        figure.evaluate((element) => parseFloat(getComputedStyle(element).fontSize)),
        label.evaluate((element) => parseFloat(getComputedStyle(element).fontSize)),
      ]);
      expect(figureSize, `${heading}: ${words}`).toBeGreaterThan(labelSize);
      figureSizes.push(figureSize);
    }
    const [leadSize, ...otherSizes] = figureSizes;
    expect(leadSize, heading).toBeGreaterThan(Math.max(...otherSizes));
  }

  const summary = modelTest.getByText('The same numbers as a table', { exact: true });
  await expect(summary).toBeVisible();
  const disclosure = modelTest.locator('details').filter({ has: page.getByText('The same numbers as a table', { exact: true }) });
  const table = disclosure.locator('table');
  await expect(disclosure).toHaveJSProperty('open', false);
  await expect(table.locator('caption')).toHaveText('Answers the recorded facts support');
  await expect(table).toBeHidden();
});

test('each court case shows its verdict icon and export set', async ({ page }) => {
  const exports = new URL('../../../data/export/', import.meta.url);
  const families = readdirSync(exports)
    .filter((file) => file.endsWith('.json') && file !== 'schema.json' && file !== 'rules-only.json')
    .map((file) => JSON.parse(readFileSync(new URL(file, exports), 'utf8')) as {
      family_id: string; title: string; set: string; facts: { people: { id: string; name: string }[] };
    });
  const { cases } = JSON.parse(readFileSync(new URL('../../src/evidence/court.json', import.meta.url), 'utf8')) as {
    cases: { cite: string; verdict: string }[];
  };
  // The heirs each figure is about, by id, from the committed release check itself.
  const release = JSON.parse(readFileSync(new URL('../../../results/check-opinions-release.json', import.meta.url), 'utf8')) as {
    families: { id: string; figures: { owners: string[] }[] }[];
  };
  expect(families).toHaveLength(9);
  expect(cases).toHaveLength(families.length);

  await page.goto('./#/check');
  await expectReady(page);
  const disclosure = page.locator('details').filter({
    has: page.getByText('Compare court figures', { exact: true }),
  });
  await expect(disclosure).not.toHaveAttribute('open', '');
  await disclosure.getByText('Compare court figures', { exact: true }).click();
  const sections = disclosure.locator('.court-case');
  await expect(sections).toHaveCount(families.length);
  for (const { family_id, title, set, facts } of families) {
    const name = title.slice(0, title.lastIndexOf(' ('));
    const courtCase = cases.find(({ cite }) => cite.startsWith(`${name}, `));
    expect(courtCase, name).toBeDefined();
    expect(set, name).toBe(name === 'Reed v. Norman' ? 'development' : 'held-out');
    const section = sections.filter({ has: page.getByRole('heading', { name: courtCase!.cite, exact: true }) });
    const chip = section.locator('.court-verdict');
    await expect(chip).toHaveText(courtCase!.verdict === 'mismatched' ? 'differs' : courtCase!.verdict);
    await expect(chip.locator('[aria-hidden="true"]')).toHaveCount(1);
    await expect(section.locator('.court-set')).toHaveText(set === 'development' ? 'Development' : 'Held-out');
    await expect(section.getByRole('link', { name: 'Open on the land' })).toHaveAttribute('href', `#/?family=${family_id}`);
    await expect(section.getByText('No court figure to check', { exact: true }))
      .toHaveCount(courtCase!.verdict === 'no decided figures' ? 1 : 0);
    // Each row names its heirs as the land names them.
    const people = new Map(facts.people.map(({ id, name: person }) => [id, person]));
    const owners = release.families.find(({ id }) => id === family_id)!.figures
      .map(({ owners: ids }) => ids.map((id) => people.get(id)!).join(', '));
    expect(owners.every(Boolean), name).toBe(true);
    await expect(section.locator('tbody th .court-owners')).toHaveText(owners);
  }
});

// Each case's citation opens the opinion as a page to read, the HTML beside the JSON file the court
// evidence names (static.case.law serves both; each HTML page was fetched and read when this changed).
test("each court case's citation opens the opinion's readable page", async ({ page }) => {
  const { cases } = JSON.parse(readFileSync(new URL('../../src/evidence/court.json', import.meta.url), 'utf8')) as {
    cases: { cite: string; url: string }[];
  };
  expect(cases).toHaveLength(9);
  await page.goto('./#/check');
  await expectReady(page);
  const disclosure = page.locator('details').filter({ has: page.getByText('Compare court figures', { exact: true }) });
  await disclosure.getByText('Compare court figures', { exact: true }).click();
  for (const { cite, url } of cases) {
    const [, path, file] = /^https:\/\/static\.case\.law\/(.+)\/cases\/([^/]+)\.json$/.exec(url)!;
    const link = disclosure.getByRole('heading', { name: cite, exact: true }).getByRole('link', { name: cite, exact: true });
    await expect(link).toHaveAttribute('href', `https://static.case.law/${path}/html/${file}.html`);
    await expect(link).toHaveAttribute('target', '_blank');
  }
  // No citation still points at a JSON file.
  await expect(disclosure.locator('.court-case a')).toHaveCount(cases.length * 2);
  await expect(disclosure.locator('.court-case a[href$=".json"]')).toHaveCount(0);
});

test('court_case_deep_link_opens_and_focuses_the_case', async ({ page }) => {
  await page.goto('./#/check?case=roach-v-roach');
  await expectReady(page);
  const disclosure = page.locator('details').filter({ hasText: 'Compare court figures' });
  await expect(disclosure).toHaveAttribute('open', '');
  const heading = disclosure.getByRole('heading', { name: /^Roach v\. Roach,/ });
  await expect(heading).toBeFocused();
  await expect(heading).toBeInViewport();
  const courtCase = disclosure.locator('.court-case').filter({ has: page.getByRole('heading', { name: /^Roach v\. Roach,/ }) });
  await courtCase.getByRole('link', { name: 'Open on the land' }).click();
  await expect(page).toHaveURL(/#\/\?family=roach-v-roach$/);
  await expect(page.locator('#land').getByText('Roach v. Roach (Ga. 2009)', { exact: true })).toBeVisible();
  await expectReady(page);
});

test('refusal_table_words_never_break_across_lines', async ({ page }) => {
  await page.goto('./#/check');
  await expectReady(page);
  const disclosure = page.getByRole('main').locator('details.record-disclosure')
    .filter({ has: page.getByText(/^Every refusal and what to do/) });
  await disclosure.locator('summary').click();
  const cells = disclosure.locator('tbody :is(th, td)');
  await expect(cells.first()).toBeVisible();
  // A code may move to a new line after an underscore and a reason or fix between words, never
  // inside a word: each word, and each piece of a code between underscores, sits on one line.
  const broken = await cells.evaluateAll((elements) => elements.flatMap((cell) => {
    const range = document.createRange();
    const walker = document.createTreeWalker(cell, NodeFilter.SHOW_TEXT);
    const pieces: string[] = [];
    for (let node = walker.nextNode(); node; node = walker.nextNode()) {
      const value = node.textContent ?? '';
      for (const match of value.matchAll(/[^\s_-]+[_-]?/g)) {
        range.setStart(node, match.index);
        range.setEnd(node, match.index + match[0].length);
        const lines = new Set([...range.getClientRects()].filter(({ width }) => width > 0).map(({ top }) => Math.round(top)));
        if (lines.size > 1) pieces.push(match[0]);
      }
    }
    return pieces;
  }));
  expect(broken).toEqual([]);
  expect(await cells.count()).toBeGreaterThan(120);
});

test('refusal_catalogue_stacks_each_row_on_a_phone', async ({ page, viewport }) => {
  await page.goto('./#/check');
  await expectReady(page);
  const disclosure = page.getByRole('main').locator('details.record-disclosure')
    .filter({ has: page.getByText(/^Every refusal and what to do/) });
  await disclosure.locator('summary').click();
  const row = disclosure.locator('tbody tr').first();
  await expect(row).toBeVisible();
  // Still a table to assistive tech, whatever the layout.
  await expect(disclosure.getByRole('table').first().getByRole('rowheader').first()).toBeVisible();
  const layout = await row.evaluate((tr) => {
    const [code, why, fix] = [...tr.children].map((cell) => cell.getBoundingClientRect());
    const cells = [...tr.querySelectorAll('td')];
    return {
      display: getComputedStyle(tr).display,
      stacked: code.bottom <= why.top + 1 && why.bottom <= fix.top + 1,
      labels: cells.map((cell) => getComputedStyle(cell, '::before').content),
    };
  });
  if ((viewport?.width ?? 0) < 600) {
    // A card: the code, then "Why", then "What to do", one under the other.
    expect(layout).toEqual({ display: 'block', stacked: true, labels: ['"Why"', '"What to do"'] });
  } else {
    expect(layout.display).toBe('table-row');
    expect(layout.stacked).toBe(false);
  }
});

test('lists every refusal with its reason and fix', async ({ page }) => {
  const { refusals } = JSON.parse(
    readFileSync(new URL('../../../docs/refusals.json', import.meta.url), 'utf8'),
  ) as { refusals: { code: string; when: string[]; reason: string; fix: string }[] };
  const groups = [
    ['phone_store', 'When the app checks its data'],
    ['entry', 'While you enter the family'],
    ['settle', 'When a death is settled'],
    ['holdings', 'When shares are read for a date'],
    ['court_check', 'When the shares are checked against a court'],
    ['model_tool', 'When a model calls a tool'],
  ] as const;

  await page.goto('./#/check');
  await expectReady(page);
  const summaryText = `Every refusal and what to do (${refusals.length})`;
  const disclosure = page.getByRole('main').locator('details.record-disclosure').filter({
    has: page.getByText(summaryText, { exact: true }),
  });
  const summary = disclosure.locator('summary');
  await expect(summary).toHaveText(summaryText);
  await expect(disclosure).toHaveJSProperty('open', false);
  await summary.click();
  await expect(disclosure.getByText('The same list is docs/refusals.md in the repository.', { exact: true })).toBeVisible();
  const doc = disclosure.getByRole('link', { name: 'docs/refusals.md', exact: true });
  await expect(doc).toHaveAttribute('href', 'https://github.com/StephenSook/every-heir/blob/main/docs/refusals.md');
  await expect(doc).toHaveAttribute('target', '_blank');
  await expect(doc).toHaveAttribute('rel', 'noopener noreferrer');
  await expect(disclosure.locator('caption')).toHaveText(groups.map(([, heading]) => heading));

  // Each table lists the same codes in the same order as docs/refusals.md, the page the docs lane writes.
  const markdown = readFileSync(new URL('../../../docs/refusals.md', import.meta.url), 'utf8');
  for (const [when, heading] of groups) {
    const table = disclosure.getByRole('table', { name: heading, exact: true });
    await expect(table.locator('thead th[scope="col"]')).toHaveText(['Code', 'Why', 'What to do']);
    await expect(table.locator('tbody tr')).toHaveCount(refusals.filter((row) => row.when.includes(when)).length);
    const section = markdown.split(`## ${heading}\n`)[1]?.split('\n## ')[0] ?? '';
    const codes = [...section.matchAll(/^\| `([a-z_]+)` \|/gm)].map(([, code]) => code);
    expect(codes.length, heading).toBeGreaterThan(0);
    await expect(table.locator('tbody th[scope="row"] code')).toHaveText(codes);
  }

  const [sample] = refusals;
  const [, heading] = groups.find(([when]) => sample.when.includes(when))!;
  const table = disclosure.getByRole('table', { name: heading, exact: true });
  const row = table.getByRole('row').filter({
    has: page.getByRole('rowheader', { name: sample.code, exact: true }),
  });
  await expect(row.locator('th[scope="row"] code')).toHaveText(sample.code);
  await expect(row.getByRole('cell')).toHaveText([sample.reason, sample.fix]);
});

const sealedCounts = () => {
  const evidence = JSON.parse(readFileSync(new URL('../../src/evidence/court.json', import.meta.url), 'utf8')) as {
    sealed: { decided_total: number; decided_matched: number; decided_mismatched: number; decided_refused: number };
  };
  const { decided_total: total, decided_matched: matched, decided_mismatched: wrong, decided_refused: refused } = evidence.sealed;
  return { total, matched, wrong, refused, chip: `Sealed court check: ${wrong} wrong, ${matched} matched, ${refused} refused with a reason` };
};

test("the land's court chip gives the case's own result and the sealed check's counts, and opens the court check", async ({ page }) => {
  const { total, matched, wrong, refused, chip: counts } = sealedCounts();
  await page.goto('./');
  await expectReady(page);
  // Reed's own result first, as the development check it was: all nine figures the court decided
  // matched. Two heirs had 1/8 and five had 1/40.
  const chip = page.getByRole('link', { name: `Development check: 2 shares of 1/8, 5 shares of 1/40, 5/8, 3/8 matched · ${counts}`,
    exact: true });
  await expect(chip).toBeVisible();
  await expect(chip).toHaveAttribute('href', '#/check');
  await chip.click();
  await expect(page.getByRole('heading', { name: 'Sealed court check', exact: true })).toBeVisible();
  // The check page gives the full line the chip shortens, refused figures included.
  await expect(page.getByRole('main').getByText(`${matched} of ${total} court figures matched.`)).toBeVisible();
  await expect(page.getByRole('main').getByText(`${wrong} wrong. ${refused} refused with a reason.`)).toBeVisible();
});

test("each court family's chip names its own case, and an edited family keeps the counts only", async ({ page }) => {
  const { chip: counts } = sealedCounts();
  // The check page's own row for Jones: 1/3 matched, 1/15 refused for these two reasons.
  await page.goto('./#/?family=jones-v-alexander');
  await expectReady(page);
  await expect(page.getByRole('link', { name: `This case: 1/3 matched, 1/15 refused (spouse not covered, election unknown) · ${counts}`,
    exact: true })).toBeVisible();
  // Gigger's figures are facts the opinion states, not a figure the court decided.
  await page.goto('./#/?family=gigger-v-white');
  await expectReady(page);
  await expect(page.getByRole('link', { name: `This case: no court figure to check · ${counts}`, exact: true })).toBeVisible();
  // Roach's 1/6 is marked uncertain in date, so the chip says the opinion states it, as the land's row does.
  await page.goto('./#/?family=roach-v-roach');
  await expectReady(page);
  await expect(page.getByRole('link', { name: `This case: 1/6 stated in the opinion · ${counts}`, exact: true })).toBeVisible();
  // An edit leaves the court record, so the chip no longer speaks for this case.
  await page.goto('./#/');
  await expectReady(page);
  await addChild(page, 'Added child');
  await expect(page.getByRole('link', { name: counts, exact: true })).toBeVisible();
});

test('the check page serves the store with its SHA-256 and the holdings query', async ({ page }, testInfo) => {
  await page.goto('./#/check');
  await expectReady(page);
  const section = page.locator('[data-store-downloads]');
  await expect(section.getByRole('heading', { level: 2 })).toHaveText('Ask the store yourself');
  const shown = (await section.locator('[data-store-sha]').textContent()) ?? '';
  const pins = readFileSync(new URL('../../../data/MANIFEST.sha256', import.meta.url), 'utf8');
  expect(pins).toContain(`${shown}  data/every-heir.rl\n`);
  const storeHref = await section.getByRole('link', { name: 'data/every-heir.rl' }).getAttribute('href');
  const digest = await page.evaluate(async (href) => {
    const response = await fetch(href ?? '', { cache: 'no-store' });
    if (!response.ok) throw new Error(`${href} answered ${response.status}`);
    const hash = await crypto.subtle.digest('SHA-256', await response.arrayBuffer());
    return [...new Uint8Array(hash)].map((byte) => byte.toString(16).padStart(2, '0')).join('');
  }, storeHref);
  expect(digest).toBe(shown);
  const queryHref = await section.getByRole('link', { name: 'cypher/holdings.cypher' }).getAttribute('href');
  const query = await page.evaluate(async (href) => (await fetch(href ?? '', { cache: 'no-store' })).text(), queryHref);
  expect(query).toBe(readFileSync(new URL('../../../cypher/holdings.cypher', import.meta.url), 'utf8'));
  const command = section.locator('[data-store-command]');
  await expect(command.locator('code')).toHaveText(/^DO_NOT_TRACK=1 relate --database data\/every-heir\.rl .*cypher\/holdings\.cypher/);
  // All of the line shows, wrapped at its spaces, and a copy is still one line.
  expect(await command.evaluate((element) => element.scrollWidth - element.clientWidth)).toBeLessThanOrEqual(0);
  expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(0);
  expect(await command.textContent()).not.toContain('\n');
  await expectAccessible(page, testInfo);
});

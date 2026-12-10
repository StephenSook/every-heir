import { readFileSync } from 'node:fs';
import { readFile } from 'node:fs/promises';
import { expect, test } from '@playwright/test';
import copy from '../../../docs/refusals.json' with { type: 'json' };
import type { WorkerRequest } from '../../src/engine/protocol';
import { parseExport } from '../../src/engine/verify';
import { unclearAnswer } from '../../src/ui/answer';
import { fillOwnFamily } from './own-family-fixture';
import { expectAccessible, expectReady, READY_TIMEOUT } from './privacy';
import { expectFoldedCode } from './refusal-codes';

const reed = parseExport(readFileSync(new URL('../../../data/export/reed-v-norman.json', import.meta.url), 'utf8'));
const roach = parseExport(readFileSync(new URL('../../../data/export/roach-v-roach.json', import.meta.url), 'utf8'));

test('a typed family can ask what if from a death card and the form', async ({ page }) => {
  await page.goto('./');
  await expectReady(page);
  const { eligibility } = await fillOwnFamily(page);
  await eligibility.selectOption('yes');
  await page.getByRole('button', { name: 'Work out shares' }).click();
  const owners = page.getByRole('list', { name: /^Owners of the tract on / });
  await expect(owners.locator('strong')).toHaveText(['1/2', '1/2'], { timeout: READY_TIMEOUT });

  await page.getByRole('button', { name: "What if Parent hadn't died?" }).click();
  const card = page.locator('.what-if-card').getByRole('region', { name: 'What-if result' });
  await expect(card.getByRole('heading')).toHaveText('If Parent had no recorded death', { timeout: READY_TIMEOUT });
  // With no recorded death, Parent's full holding stays with Parent.
  await expect(card.getByRole('row', { name: /^Parent / }).getByRole('cell')).toHaveText(['No share', '1/1']);
  for (const name of ['Child', 'Spouse']) {
    await expect(card.getByRole('row', { name: new RegExp(`^${name} `) }).getByRole('cell')).toHaveText(['1/2', 'No share']);
  }
  await card.getByRole('button', { name: 'Hide what-if result' }).click();

  await page.getByText('What if a death were different', { exact: true }).click();
  const form = page.locator('details.what-if[open]');
  await form.getByLabel('Change').selectOption('move');
  await form.getByLabel('Date of death', { exact: true }).fill('2011-05-01');
  await form.getByRole('button', { name: 'Try it' }).click();
  const result = form.getByRole('region', { name: 'What-if result' });
  await expect(result.getByRole('heading')).toHaveText('If Parent died on May 1, 2011', { timeout: READY_TIMEOUT });
  // Both people still outlive Parent under the same law and each takes half.
  for (const name of ['Child', 'Spouse']) {
    await expect(result.getByRole('row', { name: new RegExp(`^${name} `) }).getByRole('cell')).toHaveText(['1/2', '1/2']);
  }
  const change = form.getByLabel('Change');
  await expect(change.locator('option[value="era"]')).toHaveCount(1, { timeout: READY_TIMEOUT });
  await change.selectOption('era');
  await form.getByLabel('Law for deaths').selectOption('ga-ocga-53-2-1-2022');
  await form.getByRole('button', { name: 'Try it' }).click();
  await expect(result.getByRole('status')).toHaveText('Same shares under this law on May 1, 2010.', { timeout: READY_TIMEOUT });
  await expect(owners).toHaveAttribute('data-holdings-asof', '2010-05-01');
  await expect(owners.locator('strong')).toHaveText(['1/2', '1/2']);
});

test("the header's Land link leaves the form for the court family's land", async ({ page, viewport }) => {
  // A phone hides the header links; its menu's Land already does this.
  test.skip(!viewport || viewport.width < 900, 'Header links show on a desktop only');
  await page.goto('./#/?start=own');
  await expectReady(page);
  await expect(page.getByRole('heading', { level: 1, name: 'Start your own family' })).toBeVisible();
  const land = page.getByRole('navigation', { name: 'Main' }).getByRole('link', { name: 'Land', exact: true });
  await land.focus();
  await page.keyboard.press('Enter');
  const heading = page.getByRole('heading', { level: 1 });
  await expect(heading).toHaveText('8 owners. Smallest share 1/40.');
  // The land's heading takes focus, as it does on any other view change.
  await expect(heading).toBeFocused();
  await expect(page.locator('.own-family')).toBeHidden();
  await expect(land).toHaveAttribute('aria-current', 'page');
});

test("while the form works out shares, the header's Land link waits", async ({ page, viewport }) => {
  test.skip(!viewport || viewport.width < 900, 'Header links show on a desktop only');
  // Hold the worker's settle_all, so the form stays busy until the test lets it go.
  await page.addInitScript(() => {
    const post = Worker.prototype.postMessage;
    const page = window as unknown as { releaseSettle?: () => void };
    Worker.prototype.postMessage = function (this: Worker, message: unknown, ...rest: never[]) {
      const request = message as { kind?: string; step?: { call?: string } };
      if (request?.kind !== 'own_call' || request.step?.call !== 'settle_all') return post.call(this, message, ...rest);
      page.releaseSettle = () => post.call(this, message, ...rest);
    } as Worker['postMessage'];
  });
  // From the Roach family's form, the header's Land (#/) would load the Reed family under it.
  await page.goto('./#/?family=roach-v-roach&start=own');
  await expectReady(page);
  const form = page.locator('#land .own-family');
  await form.getByRole('button', { name: /^Try the \d{4} court death$/ }).click();
  await form.getByRole('button', { name: 'Work out shares' }).click();
  await expect(form).toHaveAttribute('data-busy', 'true');
  await page.waitForFunction(() => typeof (window as unknown as { releaseSettle?: unknown }).releaseSettle === 'function');
  await page.getByRole('navigation', { name: 'Main' }).getByRole('link', { name: 'Land', exact: true }).click();
  await expect(page).toHaveURL(/#\/\?family=roach-v-roach$/);
  await expect(form).toBeVisible();
  await page.evaluate(() => (window as unknown as { releaseSettle: () => void }).releaseSettle());
  await expect(form).toBeHidden();
  await expect(page.getByRole('heading', { level: 1 })).not.toHaveText('Start your own family');
});

test('the 1899 example keeps the record range of a death within a year', async ({ page }) => {
  await page.goto('./');
  await expectReady(page);
  await page.getByRole('button', { name: 'Start your own family', exact: true }).click();
  await page.getByRole('button', { name: 'Try the 1899 court death' }).click();
  const rows = page.getByRole('group', { name: 'Heirs', exact: true }).getByRole('group', { name: /^Heir \d+$/ });
  await expect(rows.first()).toBeVisible();
  const names = await rows.evaluateAll((groups) => groups.map((group) => group.querySelector('input')?.value));
  const rachel = rows.nth(names.indexOf('Rachel Norman Reed'));
  const range = rachel.locator('[data-death-range]');
  // Rachel Norman Reed died some time in 1920, by the record, not on January 1.
  await expect(range).toHaveText('Died between January 1, 1920 and December 31, 1920, as the record gives it. Changing the date makes it exact.');
  await rachel.getByLabel('Evidence date').fill('1920-03-05');
  await expect(range).toHaveCount(0);
});

test('fills the 1899 court death from the export', async ({ page }) => {
  const { facts, expected } = reed;
  const holding = facts.held[0];
  const person = (id: string) => facts.people.find((entry) => entry.id === id)!;
  const holder = person(holding.person);
  const tract = facts.tracts.find(({ id }) => id === holding.tract)!;
  const spouses = facts.married.flatMap(({ a, b }) => a === holder.id ? [b] : b === holder.id ? [a] : []);
  const children = facts.child_of.filter(({ parent }) => parent === holder.id);
  const heirs = [...new Set([...spouses, ...children.map(({ child }) => child)])];

  await page.goto('./');
  await expectReady(page);
  await fillOwnFamily(page);
  await page.getByLabel('First holder share').fill('1/3');
  const url = page.url();
  const example = page.getByRole('button', { name: 'Try the 1899 court death' });
  await example.click();
  await expect(page.getByLabel('First holder', { exact: true })).toHaveValue(holder.name);
  await expect(page.getByLabel('Tract name')).toHaveValue(tract.name);
  await expect(page.getByLabel('First holder share')).toHaveValue(`${holding.num}/${holding.den}`);
  await expect(page.getByLabel('Date of death or range')).toHaveValue(`${holder.died_from} to ${holder.died_to}`);
  await expect(page.getByRole('group', { name: /^Heir \d+$/ })).toHaveCount(heirs.length);
  for (const [index, id] of heirs.entries()) {
    const heir = person(id);
    const row = page.getByRole('group', { name: `Heir ${index + 1}`, exact: true });
    await expect(row.getByLabel('Name or role')).toHaveValue(heir.name);
    await expect(row.getByLabel('Survival evidence')).toHaveValue(heir.died_from ? 'died' : 'alive');
    await expect(row.getByLabel('Evidence date')).toHaveValue((heir.died_from ?? heir.alive_on)!);
  }
  await expect(page.getByRole('group', { name: /^Marriage \d+$/ })).toHaveCount(spouses.length);
  for (const [index, id] of spouses.entries()) {
    const row = page.getByRole('group', { name: `Marriage ${index + 1}`, exact: true });
    await expect(row.getByLabel('Surviving spouse').locator('option:checked')).toHaveText(person(id).name);
    await expect(row.getByLabel("Spouse's sex")).toHaveValue(person(id).sex!);
  }
  await expect(page.getByRole('group', { name: /^Child link \d+$/ })).toHaveCount(children.length);
  for (const [index, link] of children.entries()) {
    const row = page.getByRole('group', { name: `Child link ${index + 1}`, exact: true });
    await expect(row.getByRole('combobox', { name: 'Child', exact: true }).locator('option:checked')).toHaveText(person(link.child).name);
    await expect(row.getByRole('combobox', { name: 'Parent', exact: true }).locator('option:checked')).toHaveText(person(link.parent).name);
    await expect(row.getByRole('combobox', { name: /^Is / })).toHaveValue('yes');
  }
  await expect(page).toHaveURL(url);
  const election = page.getByRole('combobox', { name: "Widow's election" });
  await expect(election).toBeFocused();
  await expect(election).toHaveValue('');
  await election.selectOption({ label: 'Dower' });
  await example.click();
  await expect(election).toBeFocused();
  await expect(election).toHaveValue('');
  await election.selectOption({ label: "Child's part" });
  await page.getByRole('button', { name: 'Work out shares' }).click();

  const asof = holder.died_to!;
  const owners = page.getByRole('list', { name: /^Owners of the tract on / });
  await expect(owners).toBeVisible();
  await expect(owners).toHaveAttribute('data-holdings-asof', asof);
  const shares = expected[asof].filter(({ tract }) => tract === holding.tract);
  await expect(owners.getByRole('listitem')).toHaveCount(shares.length);
  // A typed family's people go to the engine by their rows (rowOrderIds), not the record's ids, so
  // each owner is found by the name the record gives.
  for (const { owner, num, den } of shares) {
    const row = owners.locator('[data-owner]').filter({ has: page.locator('.land-owner-name').getByText(person(owner).name, { exact: true }) });
    await expect(row).toHaveCount(1);
    await expect(row.locator('strong')).toHaveText(`${num}/${den}`);
  }
});

test("settles the widow's ranged death and opens on its last day, as the phones do", async ({ page }) => {
  const person = (id: string) => reed.facts.people.find((entry) => entry.id === id)!;
  const rachel = person('rachel-norman-reed');
  const jc = person('jc-reed');
  await page.goto('./');
  await expectReady(page);
  await page.getByRole('button', { name: 'Start your own family', exact: true }).click();
  await page.getByRole('button', { name: 'Try the 1899 court death' }).click();
  await page.getByRole('combobox', { name: "Widow's election" }).selectOption({ label: "Child's part" });
  // Rachel Norman Reed died some time in 1920 and leaves her share to J. C. Reed.
  await page.getByRole('button', { name: 'Add a child link' }).click();
  const link = page.getByRole('group', { name: /^Child link \d+$/ }).last();
  await link.getByRole('combobox', { name: 'Child', exact: true }).selectOption({ label: jc.name });
  await link.getByRole('combobox', { name: 'Parent', exact: true }).selectOption({ label: rachel.name });
  await link.getByRole('combobox', { name: /^Is / }).selectOption('yes');
  await page.getByRole('button', { name: 'Work out shares' }).click();

  const owners = page.getByRole('list', { name: /^Owners of the tract on / });
  await expect(owners).toHaveAttribute('data-holdings-asof', rachel.died_to!);
  await expect(owners.locator('[data-owner] .land-owner-name').getByText(jc.name, { exact: true })).toHaveCount(1);
  await expect(page.getByText(unclearAnswer)).toHaveCount(0);
});

test('loads and works out the Roach court example without requests', async ({ context, page }) => {
  const { facts, expected } = roach;
  const [holding] = facts.held;
  const person = (id: string) => facts.people.find((entry) => entry.id === id)!;
  const holder = person(holding.person);
  const tract = facts.tracts.find(({ id }) => id === holding.tract)!;
  const children = facts.child_of.filter(({ parent }) => parent === holder.id);
  const year = holder.died_from!.slice(0, 4);
  const asof = Object.keys(expected).sort().at(-1)!;
  const requests: string[] = [];
  context.on('request', (request) => requests.push(request.url()));

  await page.goto('./');
  await expectReady(page);
  await page.getByRole('button', { name: 'Start your own family', exact: true }).click();
  const submit = page.getByRole('button', { name: 'Work out shares', exact: true });
  await expect(submit).toBeEnabled();
  await expect(page.getByRole('button', { name: 'Try the 1899 court death', exact: true })).toBeVisible();
  await expect.poll(() => page.evaluate(() => Boolean(navigator.serviceWorker.controller))).toBe(true);
  const beforeExample = requests.length;
  expect(beforeExample).toBeGreaterThan(0);
  await page.getByRole('button', { name: `Try the ${year} court death`, exact: true }).click();

  await expect(page.locator('.own-family > p')).toHaveText(`Filled from the ${year} court record. Work out shares.`);
  await expect(page.getByLabel('First holder', { exact: true })).toHaveValue(holder.name);
  await expect(page.getByLabel('Tract name')).toHaveValue(tract.name);
  await expect(page.getByLabel('First holder share')).toHaveValue(`${holding.num}/${holding.den}`);
  await expect(page.getByLabel('Date of death or range')).toHaveValue(holder.died_from!);
  await expect(page.getByRole('group', { name: /^Heir \d+$/ })).toHaveCount(children.length);
  await expect(page.getByRole('group', { name: /^Child link \d+$/ })).toHaveCount(children.length);
  await expect(page.getByRole('group', { name: /^Marriage \d+$/ })).toHaveCount(facts.married.length);
  await expect(page.getByRole('combobox', { name: "Widow's election" })).toHaveCount(0);
  for (const [index, { child }] of children.entries()) {
    const heir = person(child);
    const row = page.getByRole('group', { name: `Heir ${index + 1}`, exact: true });
    await expect(row.getByLabel('Name or role')).toHaveValue(heir.name);
    await expect(row.getByLabel('Survival evidence')).toHaveValue('alive');
    await expect(row.getByLabel('Evidence date')).toHaveValue(heir.alive_on!);
    const link = page.getByRole('group', { name: `Child link ${index + 1}`, exact: true });
    await expect(link.getByRole('combobox', { name: 'Child', exact: true })).toHaveValue(child);
    await expect(link.getByRole('combobox', { name: 'Parent', exact: true }).locator('option:checked')).toHaveText(holder.name);
    await expect(link.getByRole('combobox', { name: /^Is / })).toHaveValue('yes');
  }

  await submit.click();
  const owners = page.getByRole('list', { name: /^Owners of the tract on / });
  await expect(owners).toHaveAttribute('data-holdings-asof', asof);
  const shares = expected[asof].filter(({ tract }) => tract === holding.tract);
  await expect(owners.getByRole('listitem')).toHaveCount(shares.length);
  // A typed family's people go to the engine by their rows (rowOrderIds), not the record's ids, so
  // each owner is found by the name the record gives.
  for (const { owner, num, den } of shares) {
    const row = owners.locator('[data-owner]').filter({ has: page.locator('.land-owner-name').getByText(person(owner).name, { exact: true }) });
    await expect(row).toHaveCount(1);
    await expect(row.locator('strong')).toHaveText(`${num}/${den}`);
  }
  expect(requests.slice(beforeExample)).toEqual([]);
});

test("a typed-in family carries the will notice on its form and its land, and a court family doesn't", async ({ page }, testInfo) => {
  const words = "Stop if the person who died signed a will. These shares follow Georgia's rules for a person who died without one. Ask a lawyer.";
  const notice = page.locator('[data-will-notice]');
  // One line on a desktop: the box is one line of text tall, plus its padding.
  const oneLine = () => notice.evaluate((element) => {
    const style = getComputedStyle(element);
    const padding = parseFloat(style.paddingBlockStart) + parseFloat(style.paddingBlockEnd);
    return element.getBoundingClientRect().height - padding <= parseFloat(style.lineHeight) * 1.5;
  });
  const desktop = (page.viewportSize()?.width ?? 0) >= 1024;
  await page.goto('./');
  await expectReady(page);
  await expect(notice).toHaveCount(0);
  await page.getByRole('button', { name: 'Start your own family', exact: true }).click();
  await expect(page.getByRole('note')).toHaveText(`! ${words}`);
  if (desktop) expect(await oneLine()).toBe(true);
  await page.getByRole('button', { name: `Try the ${roach.facts.people.find(({ id }) => id === roach.facts.held[0].person)!.died_from!.slice(0, 4)} court death`, exact: true }).click();
  await page.getByRole('button', { name: 'Work out shares', exact: true }).click();
  await expect(page.getByRole('list', { name: /^Owners of the tract on / })).toBeVisible();
  await expect(page.getByRole('note')).toHaveText(`! ${words}`);
  await expect(page.locator('.land-context')).toHaveCount(0);
  await expect(page.locator('.land-case p.case-label').filter({ hasText: /^Your family$/ })).toBeVisible();
  await expect(page.locator('.land-case').getByRole('button')).toHaveCount(0);
  if (desktop) expect(await oneLine()).toBe(true);
  await expectAccessible(page, testInfo);
  await page.getByRole('button', { name: 'Back to court family' }).click();
  await expectReady(page);
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('8 owners. Smallest share 1/40.');
  await expect(notice).toHaveCount(0);
});

test('shows the engine refusal card when owner shares overflow', async ({ page }) => {
  await page.goto('./');
  await expectReady(page);
  await fillOwnFamily(page, '', true);
  await page.getByRole('button', { name: 'Work out shares' }).click();
  const card = page.getByRole('alert');
  await expect(card).toContainText('share_arithmetic_out_of_range');
  await expect(card).toContainText("A share's numbers grew too large to work out exactly.");
  await expect(card).toContainText('Nothing you can add changes this. The engine stops rather than round.');
});

test('refuses unconfirmed child links and uses Land, Path and Worksheet after settlement', async ({ page }, testInfo) => {
  await page.addInitScript(() => {
    const calls: string[] = [];
    const BaseWorker = window.Worker;
    window.Worker = class extends BaseWorker {
      postMessage(message: WorkerRequest, transfer?: Transferable[] | StructuredSerializeOptions) {
        if (message.kind === 'own_call') calls.push(message.step.call);
        if (Array.isArray(transfer)) super.postMessage(message, transfer);
        else super.postMessage(message, transfer);
      }
    };
    Object.assign(window, { ownCalls: calls });
  });
  const calls = () => page.evaluate(() => (window as unknown as { ownCalls: string[] }).ownCalls);
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.goto('./');
  await expectReady(page);
  const { eligibility } = await fillOwnFamily(page);
  const submit = page.getByRole('button', { name: 'Work out shares' });
  await expect(eligibility).toHaveAccessibleName("Is Child a birth child able to inherit from Parent: not adopted out, not born outside the marriage without proof, not the parent's killer?");
  await page.evaluate(() => window.scrollTo(0, 0));
  await expectAccessible(page, testInfo);
  // No answer leaves the link unconfirmed; a definite No has its own card. Both read the catalogue.
  for (const [answer, code] of [['', 'inheritance_unconfirmed'], ['no', 'child_not_eligible']]) {
    const { reason, fix } = copy.refusals.find((row) => row.code === code)!;
    await eligibility.selectOption(answer);
    await submit.click();
    await expect(page.getByRole('alert')).toContainText(code);
    await expect(page.getByRole('alert')).toContainText(reason);
    await expect(page.getByRole('alert')).toContainText(fix);
  }
  expect(await calls()).toEqual([]);
  await eligibility.selectOption('yes');
  await submit.click();
  await expect(page.getByRole('heading', { level: 1 })).toContainText('2 owners');
  // Every death that holds a share is settled in one settle_all call after the facts are entered.
  expect(await calls()).toEqual(['add_person', 'add_holding', 'add_person', 'add_person',
    'add_marriage', 'add_child', 'settle_all', 'holdings']);
  await expect(page.getByText('Home tract', { exact: true })).toBeVisible();
  await page.locator('.land-owners').getByRole('button', { name: /Child/ }).click();
  const path = page.getByRole('dialog', { name: 'Child' });
  await expect(path.locator('[data-line-product]')).toHaveText('1/2');
  await expect(path.getByRole('link', { name: /53-2-1/ })).toBeVisible();
  await expect(path.getByText(/^Child is treated as a birth child able to inherit from Parent:/)).toBeVisible();
  await path.getByRole('button', { name: 'Close path' }).click();
  await page.getByRole('button', { name: 'Open worksheet' }).click();
  await expect(page.getByRole('heading', { name: 'Worksheet' })).toBeVisible();
  await expect(page.getByRole('row', { name: /Child.*1\/2/ })).toBeVisible();
  await expect(page.getByRole('row', { name: /Spouse.*1\/2/ })).toBeVisible();
  await expect(page.locator('[data-worksheet] .record-label')).toContainText('Rules export SHA-256');
  await expect(page.locator('[data-worksheet] code').first()).toHaveText(/^[\da-f]{64}$/);
  expect(new URL(page.url()).hash).toBe('#/worksheet');
});

test('asks for a widow election when the entered facts use that rule', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.goto('./');
  await expectReady(page);
  const { eligibility } = await fillOwnFamily(page);
  const election = page.getByRole('combobox', { name: "Widow's election" });
  await expect(election).toHaveCount(0);
  await page.getByLabel('Date of death or range').fill('1920-01-01 to 1920-01-04');
  await expect(election).toBeVisible();
  await eligibility.selectOption('yes');
  await page.getByRole('button', { name: 'Work out shares' }).click();
  await expect(page.getByRole('alert')).toContainText('election_unknown');
  await election.selectOption('child_part');
  await page.getByRole('button', { name: 'Work out shares' }).click();
  await expect(page.getByRole('heading', { level: 1 })).toContainText('2 owners');
  await expect(page.locator('.land-case time')).toHaveAttribute('datetime', '1920-01-04');
});

test('the worksheet states what the shares assume, a widow who took dower included', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.goto('./');
  await expectReady(page);
  const { eligibility } = await fillOwnFamily(page);
  await page.getByLabel('Date of death or range').fill('1920-01-01 to 1920-01-04');
  await eligibility.selectOption('yes');
  await page.getByRole('combobox', { name: "Widow's election" }).selectOption('dower');
  await page.getByRole('button', { name: 'Work out shares' }).click();
  await expect(page.getByRole('heading', { level: 1 })).toContainText('1 owner');
  await page.getByRole('button', { name: 'Open worksheet' }).click();
  const assumed = page.locator('[data-worksheet-assumptions]');
  await expect(assumed.getByRole('heading', { level: 2 })).toHaveText('What these shares assume');
  await expect(assumed.getByRole('heading', { level: 3 })).toHaveText(["Parent's death"]);
  // The release engine's sentences, in its order (src/everyheir/engine.py).
  await expect(assumed.getByRole('listitem')).toHaveText([
    'Spouse is treated as married to Parent at the death, as entered',
    "Child's birth date is not recorded; treated as born before Parent died",
    "Child is treated as a birth child able to inherit from Parent: not adopted out, not born outside the marriage without proof, not the parent's killer, as entered.",
    'Spouse took dower, so she has no share of the fee; the land is subject to her dower',
  ]);
  // Each sentence is printed once, not again under each owner's path.
  await expect(page.locator('[data-worksheet]').getByText(/is treated as a birth child/)).toHaveCount(1);
  await page.emulateMedia({ media: 'print' });
  await expect(assumed).toBeVisible();
});

test('fix this focuses the field the refusal names', async ({ page }) => {
  await page.goto('./');
  await expectReady(page);
  const { eligibility } = await fillOwnFamily(page);
  const submit = page.getByRole('button', { name: 'Work out shares' });
  const card = page.getByRole('alert');
  const fix = card.getByRole('button', { name: 'Fix this', exact: true });

  await submit.click();
  await expect(card).toContainText('inheritance_unconfirmed');
  await fix.click();
  await expect(eligibility).toBeFocused();
  await eligibility.selectOption('no');
  await submit.click();
  await expect(card).toContainText('child_not_eligible');
  await fix.click();
  await expect(eligibility).toBeFocused();

  await eligibility.selectOption('yes');
  await page.getByLabel('Date of death or range').fill('1920-01-01 to 1920-01-04');
  const election = page.getByRole('combobox', { name: "Widow's election" });
  await expect(election).toBeVisible();
  await submit.click();
  await expect(card).toContainText('election_unknown');
  await fix.click();
  await expect(election).toBeFocused();
});

test('fix this goes only where a fix exists', async ({ page }) => {
  const death = page.getByLabel('Date of death or range');
  const submit = page.getByRole('button', { name: 'Work out shares' });
  const card = page.getByRole('alert');
  const fix = card.getByRole('button', { name: 'Fix this', exact: true });
  const heir = (number: number) => page.getByRole('group', { name: `Heir ${number}`, exact: true });

  await test.step("Five surviving children and a widow who elects a child's part", async () => {
    await page.goto('./');
    await expectReady(page);
    const { eligibility } = await fillOwnFamily(page);
    await death.fill('1920-01-04');
    const aliveOn = '1921-01-01';
    for (const number of [1, 2]) await heir(number).getByLabel('Evidence date').fill(aliveOn);
    await eligibility.selectOption('yes');

    for (let number = 2; number <= 5; number++) {
      const name = `Child ${number}`;
      await page.getByRole('button', { name: 'Add an heir' }).click();
      const row = heir(number + 1);
      await row.getByLabel('Name or role').fill(name);
      await row.getByLabel('Survival evidence').selectOption('alive');
      await row.getByLabel('Evidence date').fill(aliveOn);
      await page.getByRole('button', { name: 'Add a child link' }).click();
      const link = page.getByRole('group', { name: `Child link ${number}`, exact: true });
      await link.getByRole('combobox', { name: 'Child', exact: true }).selectOption({ label: name });
      await link.getByRole('combobox', { name: 'Parent', exact: true }).selectOption({ label: 'Parent' });
      await link.getByRole('combobox', { name: /^Is / }).selectOption('yes');
    }

    await page.getByRole('combobox', { name: "Widow's election" }).selectOption({ label: "Child's part" });
    await submit.click();
    await expectFoldedCode(card, 'shares_count_unsettled');
    await expect.soft(fix).toHaveCount(0);
  });

  await test.step('A child died within the death range of the first holder', async () => {
    await page.reload();
    await expectReady(page);
    const { eligibility } = await fillOwnFamily(page);
    await death.fill('1950-01-01 to 1950-12-31');
    const evidenceDate = heir(1).getByLabel('Evidence date');
    await heir(1).getByLabel('Survival evidence').selectOption('died');
    await evidenceDate.fill('1950-06-01');
    await heir(2).getByLabel('Evidence date').fill('1960-01-01');
    await eligibility.selectOption('yes');

    await page.getByRole('button', { name: 'Add an heir' }).click();
    const grandchild = heir(3);
    await grandchild.getByLabel('Name or role').fill('Grandchild');
    await grandchild.getByLabel('Survival evidence').selectOption('alive');
    await grandchild.getByLabel('Evidence date').fill('1960-01-01');
    await page.getByRole('button', { name: 'Add a child link' }).click();
    const link = page.getByRole('group', { name: 'Child link 2', exact: true });
    await link.getByRole('combobox', { name: 'Child', exact: true }).selectOption({ label: 'Grandchild' });
    await link.getByRole('combobox', { name: 'Parent', exact: true }).selectOption({ label: 'Child' });
    await link.getByRole('combobox', { name: /^Is / }).selectOption('yes');

    await submit.click();
    await expectFoldedCode(card, 'survivorship_unclear');
    await fix.click();
    await expect(evidenceDate).toBeFocused();
  });
});

test('does not ask the election when the engine will refuse survivorship', async ({ page }) => {
  await page.goto('./');
  await expectReady(page);
  const { eligibility } = await fillOwnFamily(page);
  await page.getByLabel('Date of death or range').fill('1950-01-01 to 1950-12-31');

  const child = page.getByRole('group', { name: 'Heir 1', exact: true });
  await child.getByLabel('Survival evidence').selectOption('died');
  await child.getByLabel('Evidence date').fill('1950-06-01');
  await eligibility.selectOption('yes');

  const wife = page.getByRole('group', { name: 'Heir 2', exact: true });
  await wife.getByLabel('Name or role').fill('Wife');
  await wife.getByLabel('Evidence date').fill('1960-01-01');

  await page.getByRole('button', { name: 'Add an heir' }).click();
  const grandchild = page.getByRole('group', { name: 'Heir 3', exact: true });
  await grandchild.getByLabel('Name or role').fill('Grandchild');
  await grandchild.getByLabel('Survival evidence').selectOption('alive');
  await grandchild.getByLabel('Evidence date').fill('1960-01-01');
  await page.getByRole('button', { name: 'Add a child link' }).click();
  const link = page.getByRole('group', { name: 'Child link 2', exact: true });
  await link.getByRole('combobox', { name: 'Child', exact: true }).selectOption({ label: 'Grandchild' });
  await link.getByRole('combobox', { name: 'Parent', exact: true }).selectOption({ label: 'Child' });
  await link.getByRole('combobox', { name: /^Is / }).selectOption('yes');

  const submit = page.getByRole('button', { name: 'Work out shares' });
  await expect(submit).toBeEnabled();
  await expect(page.getByRole('combobox', { name: "Widow's election" })).toHaveCount(0);
  await submit.click();
  const card = page.getByRole('alert');
  const { code, reason } = copy.refusals.find(({ code }) => code === 'survivorship_unclear')!;
  await expectFoldedCode(card, code);
  await expect(card.getByText(reason, { exact: true })).toBeVisible();
});

test('refuses the same spouse in two marriages before working out shares', async ({ page }) => {
  await page.addInitScript(() => {
    const calls: WorkerRequest['kind'][] = [];
    const BaseWorker = window.Worker;
    window.Worker = class extends BaseWorker {
      postMessage(message: WorkerRequest, transfer?: Transferable[] | StructuredSerializeOptions) {
        calls.push(message.kind);
        if (Array.isArray(transfer)) super.postMessage(message, transfer);
        else super.postMessage(message, transfer);
      }
    };
    Object.assign(window, { workerCalls: calls });
  });
  const calls = () => page.evaluate(() => (window as unknown as { workerCalls: WorkerRequest['kind'][] }).workerCalls);
  await page.goto('./');
  await expectReady(page);
  const { eligibility } = await fillOwnFamily(page);
  await page.getByRole('group', { name: 'Heir 2', exact: true }).getByLabel('Name or role').fill('Wife');
  await page.getByLabel('Date of death or range').fill('1950-05-01');
  await eligibility.selectOption('yes');

  const marriages = page.getByRole('group', { name: 'Marriages' });
  const firstMarriage = marriages.getByRole('group', { name: 'Marriage 1', exact: true });
  await firstMarriage.getByLabel("Spouse's sex").selectOption('M');
  await marriages.getByRole('button', { name: 'Add a marriage' }).click();
  const secondMarriage = marriages.getByRole('group', { name: 'Marriage 2', exact: true });
  await secondMarriage.getByLabel('Surviving spouse').selectOption({ label: 'Wife' });
  await secondMarriage.getByLabel("Spouse's sex").selectOption('F');

  const message = 'Parent and Wife are in more than one marriage row. Enter each marriage once.';
  const election = page.getByRole('combobox', { name: "Widow's election" });
  const marriageAlert = marriages.getByRole('alert');
  await expect(marriageAlert).toBeVisible();
  await expect(marriageAlert).toHaveText(message);
  await expect(election).toHaveCount(0);

  const submit = page.getByRole('button', { name: 'Work out shares' });
  await expect(submit).toBeEnabled();
  const beforeSubmit = await calls();
  expect(beforeSubmit).toContain('own_begin');
  await submit.click();
  const submitAlert = page.locator('form > [role="alert"]');
  await expect(submitAlert).toBeVisible();
  await expect(submitAlert).toHaveText(message);
  const afterSubmit = await calls();
  expect(afterSubmit).not.toContain('own_call');
  expect(afterSubmit).toEqual(beforeSubmit);

  await firstMarriage.getByLabel("Spouse's sex").selectOption('F');
  await secondMarriage.getByRole('button', { name: 'Remove marriage' }).click();
  await expect(page.getByText(message, { exact: true })).toHaveCount(0);
  await expect(election).toBeVisible();
});

test('keeps the widow election while the death date is retyped', async ({ page }) => {
  await page.goto('./');
  await expectReady(page);
  const { eligibility } = await fillOwnFamily(page);
  const death = page.getByLabel('Date of death or range');
  await death.fill('1950-05-01');
  await eligibility.selectOption('yes');
  const election = page.getByRole('combobox', { name: "Widow's election" });
  await election.selectOption({ label: 'Dower' });

  await death.focus();
  await page.keyboard.press('End');
  await page.keyboard.press('Backspace');
  await expect(death).toHaveValue('1950-05-0');
  await expect(election).toHaveCount(0);
  await death.pressSequentially('2');
  await expect(death).toHaveValue('1950-05-02');
  await expect(election).toHaveValue('dower');

  await page.getByRole('button', { name: 'Work out shares' }).click();
  const owners = page.getByRole('list', { name: /^Owners of the tract on / });
  await expect(owners).toBeVisible();
  await expect(owners).toHaveAttribute('data-holdings-asof', '1950-05-02');
  await expect(page.getByRole('alert').filter({ hasText: 'election_unknown' })).toHaveCount(0);
});

test('keeps the widow election when a non-qualifying spouse changes', async ({ page }) => {
  await page.goto('./');
  await expectReady(page);
  const { eligibility } = await fillOwnFamily(page);
  const death = page.getByLabel('Date of death or range');
  await death.fill('1950-05-01');
  await eligibility.selectOption('yes');

  const heirs = page.getByRole('group', { name: 'Heirs', exact: true });
  const wife = heirs.getByRole('group', { name: 'Heir 2', exact: true });
  await wife.getByLabel('Name or role').fill('Wife');
  await wife.getByLabel('Evidence date').fill('1960-01-01');
  await heirs.getByRole('button', { name: 'Add an heir' }).click();
  const husband = heirs.getByRole('group', { name: 'Heir 3', exact: true });
  await husband.getByLabel('Name or role').fill('Husband');
  const husbandDate = husband.getByLabel('Evidence date');
  await husband.getByLabel('Survival evidence').selectOption('died');
  await husbandDate.fill('1940-01-01');

  await page.getByRole('button', { name: 'Add a marriage' }).click();
  const secondMarriage = page.getByRole('group', { name: 'Marriage 2', exact: true });
  await secondMarriage.getByRole('combobox', { name: 'Surviving spouse' }).selectOption({ label: 'Husband' });
  await secondMarriage.getByRole('combobox', { name: "Spouse's sex" }).selectOption('M');

  const election = page.getByRole('combobox', { name: "Widow's election" });
  await election.selectOption({ label: 'Dower' });
  await husbandDate.fill('1945-01-01');
  await expect(election).toHaveValue('dower');
  await death.fill('1950-06-01');
  await expect(election).toHaveValue('dower');

  await page.getByRole('button', { name: 'Work out shares' }).click();
  const owners = page.getByRole('list', { name: /^Owners of the tract on / });
  await expect(owners).toBeVisible();
  await expect(owners).toHaveAttribute('data-holdings-asof', '1950-06-01');
});

test('clears the widow election when the spouse changes', async ({ page }) => {
  await page.goto('./');
  await expectReady(page);
  const { eligibility } = await fillOwnFamily(page);
  await page.getByLabel('Date of death or range').fill('1950-05-01');
  await eligibility.selectOption('yes');

  const heirs = page.getByRole('group', { name: 'Heirs', exact: true });
  await heirs.getByRole('button', { name: 'Add an heir' }).click();
  const replacement = heirs.getByRole('group', { name: 'Heir 3', exact: true });
  await replacement.getByLabel('Name or role').fill('Second spouse');
  await replacement.getByRole('combobox', { name: 'Survival evidence' }).selectOption('alive');
  await replacement.getByLabel('Evidence date').fill('1951-01-01');

  const firstMarriage = page.getByRole('group', { name: 'Marriage 1', exact: true });
  await heirs.getByRole('button', { name: 'Add an heir' }).click();
  const otherSpouse = heirs.getByRole('group', { name: 'Heir 4', exact: true });
  await otherSpouse.getByLabel('Name or role').fill('Other spouse');
  await otherSpouse.getByRole('combobox', { name: 'Survival evidence' }).selectOption('died');
  await otherSpouse.getByLabel('Evidence date').fill('1949-01-01');
  await page.getByRole('button', { name: 'Add a marriage' }).click();
  const secondMarriage = page.getByRole('group', { name: 'Marriage 2', exact: true });
  await secondMarriage.getByRole('combobox', { name: 'Surviving spouse' }).selectOption({ label: 'Other spouse' });
  await secondMarriage.getByRole('combobox', { name: "Spouse's sex" }).selectOption('F');
  const election = page.getByRole('combobox', { name: "Widow's election" });
  await election.selectOption({ label: 'Dower' });

  await firstMarriage.getByRole('combobox', { name: 'Surviving spouse' }).selectOption({ label: 'Second spouse' });
  await expect(election).toHaveCount(0);
  await firstMarriage.getByRole('combobox', { name: "Spouse's sex" }).selectOption('F');
  await expect(election.locator('option:checked')).toHaveText('Unknown');
  await page.getByRole('button', { name: 'Work out shares' }).click();
  await expect(page.getByRole('alert')).toContainText('election_unknown');
});

test('clears the widow election when a different spouse qualifies', async ({ page }) => {
  await page.goto('./');
  await expectReady(page);
  const { eligibility } = await fillOwnFamily(page);
  await page.getByLabel('Date of death or range').fill('1950-05-01');
  await eligibility.selectOption('yes');

  const heirs = page.getByRole('group', { name: 'Heirs', exact: true });
  const firstWife = heirs.getByRole('group', { name: 'Heir 2', exact: true });
  await firstWife.getByLabel('Name or role').fill('First wife');
  await heirs.getByRole('button', { name: 'Add an heir' }).click();
  const secondSpouse = heirs.getByRole('group', { name: 'Heir 3', exact: true });
  await secondSpouse.getByLabel('Name or role').fill('Second spouse');
  const secondSurvival = secondSpouse.getByRole('combobox', { name: 'Survival evidence' });
  const secondDate = secondSpouse.getByLabel('Evidence date');
  await secondSurvival.selectOption('died');
  await secondDate.fill('1949-01-01');

  await page.getByRole('button', { name: 'Add a marriage' }).click();
  const secondMarriage = page.getByRole('group', { name: 'Marriage 2', exact: true });
  await secondMarriage.getByRole('combobox', { name: 'Surviving spouse' }).selectOption({ label: 'Second spouse' });
  await secondMarriage.getByRole('combobox', { name: "Spouse's sex" }).selectOption('F');

  const election = page.getByRole('combobox', { name: "Widow's election" });
  await election.selectOption('dower');
  await page.getByLabel('Tract name').fill('Updated tract');
  await firstWife.getByLabel('Name or role').fill('First wife renamed');
  await expect(election).toHaveValue('dower');

  await firstWife.getByLabel('Evidence date').fill('1949-01-01');
  await firstWife.getByRole('combobox', { name: 'Survival evidence' }).selectOption('died');
  await expect(election).toHaveCount(0);
  await secondSurvival.selectOption('alive');
  await secondDate.fill('1951-01-01');
  await expect(election.locator('option:checked')).toHaveText('Unknown');

  await page.getByRole('button', { name: 'Work out shares' }).click();
  await expect(page.getByRole('alert')).toContainText('election_unknown');
});

// An edited family: one worked out, then reopened with Change this family. Its widow's election comes
// back with it, and a new spouse in the same marriage row clears it, as on a fresh form. The people
// are the form fixture's roles plus one added role, test values only.
test('clears the widow election when a reopened family changes the spouse', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.goto('./');
  await expectReady(page);
  const { eligibility } = await fillOwnFamily(page);
  await page.getByLabel('Date of death or range').fill('1920-01-01 to 1920-01-04');
  await eligibility.selectOption('yes');
  const election = page.getByRole('combobox', { name: "Widow's election" });
  await election.selectOption('dower');
  await page.getByRole('button', { name: 'Work out shares' }).click();
  await expect(page.getByRole('heading', { level: 1 })).toContainText('1 owner');

  await page.getByRole('button', { name: 'Change this family', exact: true }).click();
  await expect(election).toHaveValue('dower');
  const heirs = page.getByRole('group', { name: 'Heirs', exact: true });
  await heirs.getByRole('button', { name: 'Add an heir' }).click();
  const replacement = heirs.getByRole('group', { name: 'Heir 3', exact: true });
  await replacement.getByLabel('Name or role').fill('Second spouse');
  await replacement.getByRole('combobox', { name: 'Survival evidence' }).selectOption('alive');
  await replacement.getByLabel('Evidence date').fill('1921-01-01');
  const marriage = page.getByRole('group', { name: 'Marriage 1', exact: true });
  await marriage.getByRole('combobox', { name: 'Surviving spouse' }).selectOption({ label: 'Second spouse' });
  await expect(election).toHaveCount(0);
  await marriage.getByRole('combobox', { name: "Spouse's sex" }).selectOption('F');
  await expect(election.locator('option:checked')).toHaveText('Unknown');
  await page.getByRole('button', { name: 'Work out shares' }).click();
  await expect(page.getByRole('alert')).toContainText('election_unknown');
});

test('the Married to picker tells a first holder and an heir with the same name apart', async ({ page }) => {
  await page.goto('./');
  await expectReady(page);
  await fillOwnFamily(page);
  await page.getByLabel('First holder', { exact: true }).fill('Alex');
  await page.getByRole('group', { name: 'Heir 1', exact: true }).getByLabel('Name or role').fill('Alex');
  const picker = page.getByRole('group', { name: 'Marriage 1', exact: true }).getByLabel('Married to');
  const labels = (await picker.locator('option').allTextContents()).map((text) => text.trim());
  expect(labels.filter((text) => text.startsWith('Alex'))).toEqual(['Alex (1)', 'Alex (2)']);
  await expect(picker.locator('option:checked')).toHaveText('Alex (1)');
});

test("a widow's election is not saved once no widow of the first holder is entered", async ({ page }) => {
  await page.goto('./');
  await expectReady(page);
  const { eligibility } = await fillOwnFamily(page);
  await page.getByLabel('Date of death or range').fill('1940-05-01');
  await eligibility.selectOption('yes');
  const election = page.getByRole('combobox', { name: "Widow's election" });
  await election.selectOption('dower');
  // The widow is married to the child instead, so the first holder's death has no widow.
  await page.getByRole('group', { name: 'Marriage 1', exact: true }).getByLabel('Married to').selectOption({ label: 'Child' });
  await expect(election).toHaveCount(0);
  const [download] = await Promise.all([page.waitForEvent('download'),
    page.getByRole('button', { name: 'Save family file' }).click()]);
  const saved = JSON.parse(await readFile(await download.path(), 'utf8')) as { electionAnswer: string };
  expect(saved.electionAnswer).toBe('');
});

test('a refusal card leaves when a marriage changes', async ({ page }) => {
  await page.goto('./');
  await expectReady(page);
  await fillOwnFamily(page);
  await page.getByRole('button', { name: 'Work out shares' }).click();
  const card = page.getByRole('alert').filter({ hasText: 'inheritance_unconfirmed' });
  await expect(card).toBeVisible();
  await page.getByRole('group', { name: 'Marriage 1', exact: true }).getByLabel('Married to').selectOption({ label: 'Child' });
  await expect(card).toHaveCount(0);
});

test("a widow's election stays hers while another marriage row is filled in", async ({ page }) => {
  await page.goto('./');
  await expectReady(page);
  const { eligibility } = await fillOwnFamily(page);
  await page.getByLabel('Date of death or range').fill('1950-05-01');
  await eligibility.selectOption('yes');
  const election = page.getByRole('combobox', { name: "Widow's election" });
  await election.selectOption('dower');
  const heirs = page.getByRole('group', { name: 'Heirs', exact: true });
  await heirs.getByRole('button', { name: 'Add an heir' }).click();
  const childSpouse = heirs.getByRole('group', { name: 'Heir 3', exact: true });
  await childSpouse.getByLabel('Name or role').fill('Child spouse');
  await childSpouse.getByRole('combobox', { name: 'Survival evidence' }).selectOption('alive');
  await childSpouse.getByLabel('Evidence date').fill('1960-01-01');
  // The new row starts married to the first holder, so for a moment she has two widows.
  await page.getByRole('button', { name: 'Add a marriage' }).click();
  const second = page.getByRole('group', { name: 'Marriage 2', exact: true });
  await second.getByLabel('Surviving spouse').selectOption({ label: 'Child spouse' });
  await second.getByLabel("Spouse's sex").selectOption('F');
  await second.getByLabel('Married to').selectOption({ label: 'Child' });
  await expect(election).toHaveValue('dower');
});

test("a widow's election is saved only for the widows it was given for", async ({ page }) => {
  await page.goto('./');
  await expectReady(page);
  const { eligibility } = await fillOwnFamily(page);
  const death = page.getByLabel('Date of death or range');
  await death.fill('1950-05-01');
  await eligibility.selectOption('yes');
  const heirs = page.getByRole('group', { name: 'Heirs', exact: true });
  await heirs.getByRole('button', { name: 'Add an heir' }).click();
  const earlier = heirs.getByRole('group', { name: 'Heir 3', exact: true });
  await earlier.getByLabel('Name or role').fill('Earlier wife');
  await earlier.getByRole('combobox', { name: 'Survival evidence' }).selectOption('died');
  await earlier.getByLabel('Evidence date').fill('1949-01-01');
  await page.getByRole('button', { name: 'Add a marriage' }).click();
  const second = page.getByRole('group', { name: 'Marriage 2', exact: true });
  await second.getByLabel('Surviving spouse').selectOption({ label: 'Earlier wife' });
  await second.getByLabel("Spouse's sex").selectOption('F');
  const election = page.getByRole('combobox', { name: "Widow's election" });
  await election.selectOption('dower');
  // The widow the answer was for leaves. The earlier wife died first, so nobody qualifies.
  await page.getByRole('group', { name: 'Marriage 1', exact: true }).getByRole('button', { name: 'Remove marriage' }).click();
  await expect(election).toHaveCount(0);
  const [download] = await Promise.all([page.waitForEvent('download'),
    page.getByRole('button', { name: 'Save family file' }).click()]);
  const contents = await readFile(await download.path());
  expect((JSON.parse(contents.toString('utf8')) as { electionAnswer: string }).electionAnswer).toBe('');

  await page.reload();
  await expectReady(page);
  await page.getByRole('button', { name: 'Start your own family', exact: true }).click();
  await page.getByLabel('Open family file').setInputFiles({ name: 'every-heir-family.json', mimeType: 'application/json', buffer: contents });
  await expect(death).toHaveValue('1950-05-01');
  // An earlier death makes the earlier wife the widow. Nobody has answered for her.
  await death.fill('1940-05-01');
  await expect(election.locator('option:checked')).toHaveText('Unknown');
});

test('a refusal card leaves when a spouse is renamed or their sex changes', async ({ page }) => {
  await page.goto('./');
  await expectReady(page);
  await fillOwnFamily(page);
  const submit = page.getByRole('button', { name: 'Work out shares' });
  const card = page.getByRole('alert').filter({ hasText: 'inheritance_unconfirmed' });
  await submit.click();
  await expect(card).toBeVisible();
  await page.getByRole('group', { name: 'Marriage 1', exact: true }).getByLabel("Spouse's sex").selectOption('M');
  await expect(card).toHaveCount(0);
  await submit.click();
  await expect(card).toBeVisible();
  await page.getByRole('group', { name: 'Heir 2', exact: true }).getByLabel('Name or role').fill('Spouse renamed');
  await expect(card).toHaveCount(0);
});

test("a file from before widows were saved with the election opens without its answer", async ({ page }) => {
  await page.goto('./');
  await expectReady(page);
  await page.getByRole('button', { name: 'Start your own family', exact: true }).click();
  // The 1899 court family as an older page saved it: an answer, but not whose it is.
  const shared = JSON.parse(readFileSync(new URL('../fixtures/family-file-roundtrip.json', import.meta.url), 'utf8')) as {
    file: Record<string, unknown>;
  };
  const older = { ...shared.file };
  delete older.electionFor;
  expect(older.electionAnswer).toBe('child_part');
  await page.getByLabel('Open family file').setInputFiles({ name: 'every-heir-family.json', mimeType: 'application/json',
    buffer: Buffer.from(JSON.stringify(older)) });
  await expect(page.getByRole('combobox', { name: "Widow's election" }).locator('option:checked')).toHaveText('Unknown');
});

test("a duplicate marriage among the heirs doesn't drop the first holder's widow's election", async ({ page }) => {
  await page.goto('./');
  await expectReady(page);
  const { eligibility } = await fillOwnFamily(page);
  await page.getByLabel('Date of death or range').fill('1950-05-01');
  await eligibility.selectOption('yes');
  const election = page.getByRole('combobox', { name: "Widow's election" });
  await election.selectOption('dower');
  const heirs = page.getByRole('group', { name: 'Heirs', exact: true });
  await heirs.getByRole('button', { name: 'Add an heir' }).click();
  const childSpouse = heirs.getByRole('group', { name: 'Heir 3', exact: true });
  await childSpouse.getByLabel('Name or role').fill('Child spouse');
  await childSpouse.getByRole('combobox', { name: 'Survival evidence' }).selectOption('alive');
  await childSpouse.getByLabel('Evidence date').fill('1960-01-01');
  for (const number of [2, 3]) {
    await page.getByRole('button', { name: 'Add a marriage' }).click();
    const row = page.getByRole('group', { name: `Marriage ${number}`, exact: true });
    await row.getByLabel('Married to').selectOption({ label: 'Child' });
    await row.getByLabel('Surviving spouse').selectOption({ label: 'Child spouse' });
    await row.getByLabel("Spouse's sex").selectOption('F');
  }
  await expect(page.getByText('Child and Child spouse are in more than one marriage row. Enter each marriage once.')).toBeVisible();
  await expect(election).toHaveValue('dower');
  const [download] = await Promise.all([page.waitForEvent('download'),
    page.getByRole('button', { name: 'Save family file' }).click()]);
  const saved = JSON.parse(await readFile(await download.path(), 'utf8')) as { electionAnswer: string };
  expect(saved.electionAnswer).toBe('dower');
});

test('a refusal card leaves when a date changes', async ({ page }) => {
  await page.goto('./');
  await expectReady(page);
  await fillOwnFamily(page);
  const submit = page.getByRole('button', { name: 'Work out shares' });
  const card = page.getByRole('alert').filter({ hasText: 'inheritance_unconfirmed' });
  await submit.click();
  await expect(card).toBeVisible();
  await page.getByLabel('Date of death or range').fill('2010-05-02');
  await expect(card).toHaveCount(0);
  await submit.click();
  await expect(card).toBeVisible();
  await page.getByRole('group', { name: 'Heir 1', exact: true }).getByLabel('Evidence date').fill('2015-01-02');
  await expect(card).toHaveCount(0);
});

test("a file whose election names someone who isn't a widow opens with no answer", async ({ page }) => {
  await page.goto('./');
  await expectReady(page);
  await page.getByRole('button', { name: 'Start your own family', exact: true }).click();
  // The 1899 court family, hand-edited to say the answer was J. C. Reed's (row 2), not the widow's.
  const shared = JSON.parse(readFileSync(new URL('../fixtures/family-file-roundtrip.json', import.meta.url), 'utf8')) as {
    file: Record<string, unknown>;
  };
  const edited = { ...shared.file, electionFor: [2] };
  await page.getByLabel('Open family file').setInputFiles({ name: 'every-heir-family.json', mimeType: 'application/json',
    buffer: Buffer.from(JSON.stringify(edited)) });
  const election = page.getByRole('combobox', { name: "Widow's election" });
  await expect(election.locator('option:checked')).toHaveText('Unknown');
  // Even if that person is then entered as the first holder's widow, nobody answered for them.
  const marriage = page.getByRole('group', { name: 'Marriage 1', exact: true });
  await marriage.getByLabel('Surviving spouse').selectOption({ label: 'J. C. Reed' });
  await marriage.getByLabel("Spouse's sex").selectOption('F');
  await expect(election.locator('option:checked')).toHaveText('Unknown');
});

test("a widow's election survives a save while one of the first holder's marriages is entered twice", async ({ page }) => {
  await page.goto('./');
  await expectReady(page);
  const { eligibility } = await fillOwnFamily(page);
  await page.getByLabel('Date of death or range').fill('1950-05-01');
  await eligibility.selectOption('yes');
  const election = page.getByRole('combobox', { name: "Widow's election" });
  await election.selectOption('dower');
  const heirs = page.getByRole('group', { name: 'Heirs', exact: true });
  await heirs.getByRole('button', { name: 'Add an heir' }).click();
  const earlier = heirs.getByRole('group', { name: 'Heir 3', exact: true });
  await earlier.getByLabel('Name or role').fill('Earlier wife');
  await earlier.getByRole('combobox', { name: 'Survival evidence' }).selectOption('died');
  await earlier.getByLabel('Evidence date').fill('1940-01-01');
  for (const number of [2, 3]) {
    await page.getByRole('button', { name: 'Add a marriage' }).click();
    const row = page.getByRole('group', { name: `Marriage ${number}`, exact: true });
    await row.getByLabel('Surviving spouse').selectOption({ label: 'Earlier wife' });
    await row.getByLabel("Spouse's sex").selectOption('F');
  }
  await expect(election).toHaveCount(0);
  const [download] = await Promise.all([page.waitForEvent('download'),
    page.getByRole('button', { name: 'Save family file' }).click()]);
  const contents = await readFile(await download.path());
  const saved = JSON.parse(contents.toString('utf8')) as { electionAnswer: string; electionFor?: number[] };
  // The answer was the widow's, heir 2.
  expect([saved.electionAnswer, saved.electionFor]).toEqual(['dower', [2]]);

  await page.reload();
  await expectReady(page);
  await page.getByRole('button', { name: 'Start your own family', exact: true }).click();
  await page.getByLabel('Open family file').setInputFiles({ name: 'every-heir-family.json', mimeType: 'application/json', buffer: contents });
  await page.getByRole('group', { name: 'Marriage 3', exact: true }).getByRole('button', { name: 'Remove marriage' }).click();
  await expect(election).toHaveValue('dower');
});

// The marriage and child sections wait for an heir, and say so, so their buttons aren't a dead end.
test('the marriage and child sections say they need an heir first', async ({ page }, testInfo) => {
  await page.goto('./');
  await expectReady(page);
  await page.getByRole('button', { name: 'Start your own family', exact: true }).click();
  const marriages = page.getByRole('group', { name: 'Marriages', exact: true });
  const children = page.getByRole('group', { name: 'Children', exact: true });
  for (const [group, button] of [[marriages, 'Add a marriage'], [children, 'Add a child link']] as const) {
    await expect(group.getByText('Add an heir first.', { exact: true })).toBeVisible();
    await expect(group.getByRole('button', { name: button })).toBeDisabled();
    await expect(group.getByRole('button', { name: button })).toHaveAccessibleDescription('Add an heir first.');
  }
  await expectAccessible(page, testInfo);
  await page.getByRole('group', { name: 'Heirs', exact: true }).getByRole('button', { name: 'Add an heir' }).click();
  await expect(page.getByText('Add an heir first.', { exact: true })).toHaveCount(0);
  await expect(marriages.getByRole('button', { name: 'Add a marriage' })).toBeEnabled();
});

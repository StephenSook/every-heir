import { execFileSync } from 'node:child_process';
import { readFileSync } from 'node:fs';
import { expect, test, type Page, type Request } from '@playwright/test';
import { parseExactJson } from '../../src/engine/rational';
import { expectAccessibleFromTop, expectReady } from './privacy';

type Entry = { call: string; args: Record<string, unknown> };
type Case = {
  entries: Entry[];
  settled: { person: string; refused_codes?: string[] }[];
  owners: Record<string, Record<string, string>>;
};
const root = new URL('../../../', import.meta.url);
const vectors = parseExactJson(readFileSync(new URL('web/tests/fixtures/own-family-vectors.json', root), 'utf8')) as {
  cases: Record<string, Case>;
};
const reasons = new Map((JSON.parse(readFileSync(new URL('docs/refusals.json', root), 'utf8')) as {
  refusals: { code: string; reason: string }[];
}).refusals.map(({ code, reason }) => [code, reason]));

function names(entries: Entry[]) {
  return new Map(entries.filter(({ call }) => call === 'add_person').map(({ args }) => [String(args.id), String(args.name)]));
}

// Type one vector family into Start your own family, the way a reader would.
async function enterFamily(page: Page, entries: Entry[]) {
  const name = names(entries);
  const holder = entries.find(({ call }) => call === 'add_holding')!.args;
  const first = entries.find(({ call, args }) => call === 'add_person' && args.id === holder.person)!.args;
  await page.getByRole('button', { name: 'Start your own family', exact: true }).click();
  await page.getByLabel('First holder', { exact: true }).fill(String(first.name));
  await page.getByLabel('Tract name').fill(String(holder.tract_name));
  await page.getByLabel('First holder share').fill(`${holder.num}/${holder.den}`);
  await page.getByLabel('Date of death or range').fill((first.died as string[])[0]);
  const heirs = page.getByRole('group', { name: 'Heirs', exact: true });
  const people = entries.filter(({ call, args }) => call === 'add_person' && args.id !== holder.person);
  for (const [index, { args }] of people.entries()) {
    await heirs.getByRole('button', { name: 'Add an heir' }).click();
    const row = heirs.getByRole('group', { name: `Heir ${index + 1}`, exact: true });
    await row.getByLabel('Name or role').fill(String(args.name));
    await row.getByRole('combobox', { name: 'Survival evidence' }).selectOption(args.died ? 'died' : 'alive');
    await row.getByLabel('Evidence date').fill(args.died ? (args.died as string[])[0] : String(args.alive_on));
  }
  // Each marriage: the person picked under "Married to", the spouse and the spouse's sex.
  const sexes = new Map(people.map(({ args }) => [String(args.id), String(args.sex ?? '')]));
  const marriages = entries.filter(({ call }) => call === 'add_marriage');
  for (const [index, { args }] of marriages.entries()) {
    await page.getByRole('button', { name: 'Add a marriage' }).click();
    const row = page.getByRole('group', { name: `Marriage ${index + 1}`, exact: true });
    await row.getByRole('combobox', { name: 'Married to' }).selectOption({ label: name.get(String(args.a))! });
    await row.getByRole('combobox', { name: 'Surviving spouse' }).selectOption({ label: name.get(String(args.b))! });
    await row.getByRole('combobox', { name: "Spouse's sex" }).selectOption(sexes.get(String(args.b))!);
  }
  const links = entries.filter(({ call }) => call === 'add_child');
  for (const [index, { args }] of links.entries()) {
    await page.getByRole('button', { name: 'Add a child link' }).click();
    const link = page.getByRole('group', { name: `Child link ${index + 1}`, exact: true });
    await link.getByRole('combobox', { name: 'Child', exact: true }).selectOption({ label: name.get(String(args.child))! });
    await link.getByRole('combobox', { name: 'Parent', exact: true }).selectOption({ label: name.get(String(args.parent))! });
    await link.getByRole('combobox', { name: /^Is / }).selectOption('yes');
  }
}

async function ownersOnScreen(page: Page) {
  const rows = page.locator('.land-owners [data-owner]');
  await expect(rows.first()).toBeVisible();
  const owners: Record<string, string> = {};
  for (const row of await rows.all()) {
    owners[(await row.locator('.land-owner-name').innerText()).trim()] = (await row.locator('strong').innerText()).trim();
  }
  return owners;
}

function stoppedDay(entries: Entry[], person: string) {
  return (entries.find(({ call, args }) => call === 'add_person' && args.id === person)!.args.died as string[])[1];
}

function byName(entries: Entry[], owners: Record<string, string>) {
  const name = names(entries);
  return Object.fromEntries(Object.entries(owners).map(([id, share]) => [name.get(id)!, share]));
}

test('the vector file is what the Python engine gives now', () => {
  const check = execFileSync('uv', ['run', '--frozen', 'python', '-I', 'web/tests/fixtures/own-family-vectors.py', '--check'], {
    cwd: root, encoding: 'utf8',
  });
  expect(check.trim()).toBe('own-family-vectors.json is current');
});

test('a family typed in splits death by death, with nothing sent or stored', async ({ context, page }, testInfo) => {
  const { entries, owners } = vectors.cases.three_generations;
  const requests: Request[] = [];
  context.on('request', (request) => requests.push(request));
  await page.goto('./');
  await expectReady(page);
  await expect.poll(() => page.evaluate(() => Boolean(navigator.serviceWorker.controller))).toBe(true);
  const storage = () => page.evaluate(() => ({ local: { ...localStorage }, session: { ...sessionStorage } }));
  await enterFamily(page, entries);
  const before = requests.length;
  const stored = await storage();
  await page.getByRole('button', { name: 'Work out shares', exact: true }).click();

  // The land opens after the last death: the heir who inherited and died later has passed it on.
  const [firstDeath, lastDeath] = Object.keys(owners).sort();
  await expect(page.locator('.land-owners')).toHaveAttribute('data-holdings-asof', lastDeath);
  expect(await ownersOnScreen(page)).toEqual(byName(entries, owners[lastDeath]));
  await page.getByRole('button', { name: 'Previous death', exact: true }).click();
  await expect(page.locator('.land-owners')).toHaveAttribute('data-holdings-asof', new RegExp(`^${firstDeath.slice(0, 4)}-`));
  expect(await ownersOnScreen(page)).toEqual(byName(entries, owners[firstDeath]));

  expect(requests.slice(before).map((request) => request.url())).toEqual([]);
  expect(await storage()).toEqual(stored);
  await expectAccessibleFromTop(page, testInfo);
});

test('an heir who died before the first holder takes nothing', async ({ page }) => {
  const { entries, owners, settled } = vectors.cases.heir_died_first;
  expect(settled.map(({ person }) => person)).toEqual(['x']);
  await page.goto('./');
  await expectReady(page);
  await enterFamily(page, entries);
  await page.getByRole('button', { name: 'Work out shares', exact: true }).click();
  const [asof] = Object.keys(owners);
  await expect(page.locator('.land-owners')).toHaveAttribute('data-holdings-asof', asof);
  expect(await ownersOnScreen(page)).toEqual(byName(entries, owners[asof]));
});

test('two heirs who died the same day stop that death with the unclear-order refusal', async ({ page }) => {
  const { entries, settled, owners } = vectors.cases.same_day_heirs;
  const stopped = settled.at(-1)!;
  expect(stopped.refused_codes).toEqual(['survivorship_unclear']);
  await page.goto('./');
  await expectReady(page);
  await enterFamily(page, entries);
  await page.getByRole('button', { name: 'Work out shares', exact: true }).click();
  // The settled first death opens on the land; the stopped death is named with the engine's reason,
  // as a court family's refused death is, and passes nothing on.
  const [asof] = Object.keys(owners).sort();
  await expect(page.locator('.land-owners')).toHaveAttribute('data-holdings-asof', asof);
  expect(await ownersOnScreen(page)).toEqual(byName(entries, owners[asof]));
  const name = names(entries).get(stopped.person)!;
  // A name that starts lowercase reads as a role, which takes "The death of" (refusal-text.ts deathOf).
  const death = /^[a-z]|\)$/.test(name) ? `The death of ${name}` : `${name}'s death`;
  const line = `${death} is not worked out: ${reasons.get('survivorship_unclear')}`;
  await expect(page.getByText(line, { exact: true })).toBeVisible();

  // After the stopped death the share stays with that person, estate not worked out: never passed on,
  // never shown as living.
  await page.getByRole('button', { name: 'Next death', exact: true }).click();
  const after = stoppedDay(entries, stopped.person);
  await expect(page.locator('.land-owners')).toHaveAttribute('data-holdings-asof', after);
  expect(await ownersOnScreen(page)).toEqual(byName(entries, owners[after]));
  const row = page.locator('.land-owners [data-owner]').filter({ hasText: name });
  const button = row.getByRole('button');
  const waitedOn = `Waiting on ${death.replace(/^The /, 'the ')}`;
  await expect(row.locator('.land-owner-estate')).toHaveText('estate not worked out');
  await expect(button).toHaveAccessibleName(/, estate not worked out, \d+\/\d+, \d+ lines? of descent$/);
  await expect(row.getByText(waitedOn, { exact: true })).toBeVisible();
  await expect(button).toHaveAccessibleDescription(waitedOn);
  // On the bar that share is hatched as waiting, labeled with the death it waits on, its own; every
  // other owner keeps the pattern its place gives it, as its swatch shows.
  // The page gives the people it enters its own ids.
  const id = (await row.getAttribute('data-owner'))!;
  const piece = page.locator(`.land-strip > [data-segment-owners='${JSON.stringify([id])}']`);
  await expect(piece).toHaveAttribute('data-pattern', 'waiting');
  await expect(piece).toHaveAttribute('data-waiting-on', name);
  await expect(row.locator('.land-swatch')).toHaveAttribute('data-pattern', 'waiting');
  // Its label, or the folded label it shares on a narrow bar, names that death on hover.
  const escapedWaiting = waitedOn.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  await expect(page.locator(`.land-label[data-label-owners*='"${id}"']`))
    .toHaveAttribute('title', new RegExp(`(^|, )${escapedWaiting} \\d+/\\d+(,|$)`));
  for (const other of await page.locator('.land-strip > [data-segment="owner"]').all()) {
    const [owner] = JSON.parse((await other.getAttribute('data-segment-owners'))!) as string[];
    if (owner === id) continue;
    const pattern = await other.getAttribute('data-pattern');
    expect(pattern).toMatch(/^[012]$/);
    await expect(page.locator(`.land-owners [data-owner="${owner}"] .land-swatch`)).toHaveAttribute('data-pattern', pattern!);
  }
  const summary = page.locator('.signatures > summary');
  if (await summary.isVisible()) await summary.click();
  else await page.getByRole('button', { name: /^Whose signature/ }).click();
  await expect(page.locator('.signatures tr').filter({ hasText: name }).getByRole('cell').nth(1)).toContainText('Estate unsettled');
  await page.keyboard.press('Escape');
  await page.getByRole('button', { name: 'Open worksheet', exact: true }).click();
  const section = page.locator('[data-worksheet-owner]').filter({ has: page.getByRole('heading', { name: new RegExp(`^${name}`) }) });
  await expect(section.getByText(/^Facts still missing\./).locator('..')).toContainText(line);
});

test('the 1899 example names the 1920 death it cannot settle without claiming no heir lived', async ({ page }, testInfo) => {
  await page.goto('./');
  await expectReady(page);
  await page.getByRole('button', { name: 'Start your own family', exact: true }).click();
  await page.getByRole('button', { name: 'Try the 1899 court death' }).click();
  await page.getByRole('combobox', { name: "Widow's election" }).selectOption('child_part');
  await page.getByRole('button', { name: 'Work out shares', exact: true }).click();
  await expect(page.locator('.land-owners')).toBeVisible();
  // No one entered outlived her (her husband, entered, died first): a next step, not a stop card.
  const next = page.locator('[data-stopped-death][data-next-step]');
  await expect(next).toHaveCount(1);
  await expect(next).toBeVisible();
  await expect(next).toHaveText('Next: under the rules here, no one entered is an heir of Rachel Norman Reed who outlived that death, so it is not worked out. If one who did is missing, add them and work out shares again.');
  await expect(page.locator('.land-stop')).toHaveCount(0);
  await expect(page.getByText(reasons.get('no_heirs_in_scope')!)).toHaveCount(0);
  await page.screenshot({ path: testInfo.outputPath('next-step.png') });
  await expectAccessibleFromTop(page, testInfo);
});

for (const name of ['holders_widow', 'heirs_widow', 'both_widows', 'heir_no_spouse_entered']) {
  test(`${name}: each marriage counts only at the death of the person it was entered for`, async ({ page }) => {
    const { entries, owners } = vectors.cases[name];
    await page.goto('./');
    await expectReady(page);
    await enterFamily(page, entries);
    await page.getByRole('button', { name: 'Work out shares', exact: true }).click();
    const dates = Object.keys(owners).sort();
    for (const [index, asof] of [...dates].reverse().entries()) {
      if (index) await page.getByRole('button', { name: 'Previous death', exact: true }).click();
      await expect(page.locator('.land-owners')).toHaveAttribute('data-holdings-asof', asof);
      expect(await ownersOnScreen(page)).toEqual(byName(entries, owners[asof]));
    }
  });
}

test("the worksheet says when an heir's death assumes no spouse survived", async ({ page }) => {
  const line = 'No surviving spouse was entered for child b. This assumes none survived.';
  for (const [name, count] of [['heir_no_spouse_entered', 1], ['heirs_widow', 0]] as const) {
    await page.goto('./');
    await expectReady(page);
    await enterFamily(page, vectors.cases[name].entries);
    await page.getByRole('button', { name: 'Work out shares', exact: true }).click();
    await expect(page.locator('.land-owners')).toHaveAttribute('data-holdings-asof', '2005-06-01');
    await page.getByRole('button', { name: 'Open worksheet', exact: true }).click();
    // The form gives each heir its own id, so the sections are found by the death they name.
    const death = (who: string) => page.locator('[data-assumptions-for]')
      .filter({ has: page.getByRole('heading', { name: `${who}'s death`, exact: true }) });
    await expect(death('child b')).toBeVisible();
    await expect(death('child b').locator('li').filter({ hasText: line })).toHaveCount(count);
    await expect(death('first holder').locator('li').filter({ hasText: /^No surviving spouse/ })).toHaveCount(0);
  }
});

// A replay steps through the same stops as Previous and Next death, so it holds on the March death
// before the September one in the same year. Small test inputs, not a family record.
test('a replay stops on each of two deaths in the same year', async ({ page }) => {
  test.setTimeout(60_000);
  await page.emulateMedia({ reducedMotion: 'no-preference' });
  const entries: Entry[] = [
    { call: 'add_person', args: { id: 'x', name: 'first holder', died: ['2001-03-01', '2001-03-01'], sex: 'M' } },
    { call: 'add_holding', args: { person: 'x', tract: 'tract', tract_name: 'the home place', num: 1, den: 1 } },
    { call: 'add_person', args: { id: 'a', name: 'child a', alive_on: '2012-01-01' } },
    { call: 'add_child', args: { child: 'a', parent: 'x' } },
    { call: 'add_person', args: { id: 'b', name: 'child b', died: ['2001-09-01', '2001-09-01'] } },
    { call: 'add_child', args: { child: 'b', parent: 'x' } },
    { call: 'add_person', args: { id: 'c', name: 'grandchild c', alive_on: '2012-01-01' } },
    { call: 'add_child', args: { child: 'c', parent: 'b' } },
  ];
  await page.goto('./');
  await expectReady(page);
  await enterFamily(page, entries);
  await page.getByRole('button', { name: 'Work out shares', exact: true }).click();
  await expect(page.locator('.land-owners')).toHaveAttribute('data-holdings-asof', '2001-09-01');
  // Every date the owner list shows during the replay, in order.
  await page.evaluate(() => {
    const seen: string[] = [];
    (window as unknown as { replayDates: string[] }).replayDates = seen;
    new MutationObserver(() => {
      const asof = document.querySelector('.land-owners')?.getAttribute('data-holdings-asof');
      if (asof && seen.at(-1) !== asof) seen.push(asof);
    }).observe(document.body, { subtree: true, childList: true, attributes: true, attributeFilter: ['data-holdings-asof'] });
  });
  await page.getByRole('button', { name: /^Replay from / }).click();
  await expect(page.getByRole('button', { name: 'Pause replay' })).toBeVisible();
  await expect(page.getByRole('button', { name: /^Replay from / })).toBeVisible({ timeout: 20_000 });
  const dates = await page.evaluate(() => (window as unknown as { replayDates: string[] }).replayDates);
  expect(dates.slice(dates.indexOf('2001-03-01'))).toEqual(['2001-03-01', '2001-09-01']);
});

// Two deaths in one year are two steps: Previous and Next death stop on each death's own day, so the
// owners between them can be read. Small test inputs, not a family record.
test('Previous and Next death stop on each of two deaths in the same year', async ({ page }) => {
  const entries: Entry[] = [
    { call: 'add_person', args: { id: 'x', name: 'first holder', died: ['2001-03-01', '2001-03-01'], sex: 'M' } },
    { call: 'add_holding', args: { person: 'x', tract: 'tract', tract_name: 'the home place', num: 1, den: 1 } },
    { call: 'add_person', args: { id: 'a', name: 'child a', alive_on: '2012-01-01' } },
    { call: 'add_child', args: { child: 'a', parent: 'x' } },
    { call: 'add_person', args: { id: 'b', name: 'child b', died: ['2001-09-01', '2001-09-01'] } },
    { call: 'add_child', args: { child: 'b', parent: 'x' } },
    { call: 'add_person', args: { id: 'c', name: 'grandchild c', alive_on: '2012-01-01' } },
    { call: 'add_child', args: { child: 'c', parent: 'b' } },
  ];
  await page.goto('./');
  await expectReady(page);
  await enterFamily(page, entries);
  await page.getByRole('button', { name: 'Work out shares', exact: true }).click();
  const owners = page.locator('.land-owners');
  const slider = page.getByRole('slider', { name: 'Year' });
  const previous = page.getByRole('button', { name: 'Previous death', exact: true });
  const next = page.getByRole('button', { name: 'Next death', exact: true });
  // The family opens after its last death, the later of the two in 2001.
  await expect(owners).toHaveAttribute('data-holdings-asof', '2001-09-01');
  expect(await ownersOnScreen(page)).toEqual({ 'child a': '1/2', 'grandchild c': '1/2' });
  await expect(slider).toHaveAttribute('aria-valuetext', '2001, first holder and child b died');
  await previous.click();
  await expect(owners).toHaveAttribute('data-holdings-asof', '2001-03-01');
  expect(await ownersOnScreen(page)).toEqual({ 'child a': '1/2', 'child b': '1/2' });
  await expect(slider).toHaveValue('2001');
  await expect(slider).toHaveAttribute('aria-valuetext', 'March 1, 2001, first holder died');
  await expect(previous).toBeDisabled();
  await next.click();
  await expect(owners).toHaveAttribute('data-holdings-asof', '2001-09-01');
  expect(await ownersOnScreen(page)).toEqual({ 'child a': '1/2', 'grandchild c': '1/2' });
  await expect(next).toBeDisabled();
});

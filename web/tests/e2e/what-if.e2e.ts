import { readFileSync } from 'node:fs';
import { expect, test, type Page } from '@playwright/test';
import copy from '../../../docs/refusals.json' with { type: 'json' };
import { expectAccessibleFromTop, expectReady } from './privacy';

function whatIf(page: Page) {
  return page.locator('details.what-if');
}

async function tryIt(page: Page, person: string, died?: [string, string?]) {
  const panel = whatIf(page);
  await panel.getByRole('combobox', { name: 'Person' }).selectOption({ label: person });
  if (died) {
    await panel.getByRole('combobox', { name: 'Change' }).selectOption({ label: 'Died on another date' });
    await panel.getByLabel('Date of death').fill(died[0]);
    await panel.getByLabel('End of range (optional)').fill(died[1] ?? '');
  } else {
    await panel.getByRole('combobox', { name: 'Change' }).selectOption({ label: 'No recorded death' });
  }
  await panel.getByRole('button', { name: 'Try it' }).click();
}

test('a what-if with no recorded death for Rachel Norman Reed keeps her half with her', async ({ page }, testInfo) => {
  await page.goto('./#/?asof=1920-12-31');
  await expectReady(page);
  const headline = await page.getByRole('heading', { level: 1 }).textContent();
  const panel = whatIf(page);
  await expect(panel).not.toHaveAttribute('open');
  await panel.locator('summary').click();
  await expect(panel.getByRole('combobox', { name: 'Person' }).locator('option'))
    .toHaveText(['J. J. Reed (1899)', 'Rachel Norman Reed (1920)']);

  await tryIt(page, 'Rachel Norman Reed (1920)');
  const result = panel.getByRole('region', { name: 'What-if result' });
  await expect(result.getByRole('heading', { level: 3 })).toHaveText('If Rachel Norman Reed had no recorded death');
  // Her eight heirs' shares go, and her half stays with her: nine owners change.
  await expect(result.getByRole('status')).toHaveText('9 owners change on December 31, 1920.');
  await expect(result.locator('[data-what-if-owner="jc-reed"] > *')).toHaveText(['J. C. Reed Changed', '5/8', '1/2']);
  await expect(result.locator('[data-what-if-owner="rachel-norman-reed"] > *'))
    .toHaveText(['Rachel Norman Reed Changed', 'No share', '1/2']);
  await expect(result.locator('[data-what-if-owner="jb-norman"] > *')).toHaveText(['J. B. Norman Changed', '1/8', 'No share']);
  await expect(result.locator('[data-what-if-owner="jc-reed"] .what-if-tag')).toHaveText('Changed');
  await expect(result.locator('tr[data-changed]')).toHaveCount(9);
  await expect(result.getByText('Tried on a copy. The family\'s land is unchanged.')).toBeVisible();

  // The family's own land does not move.
  await expect(page.getByRole('heading', { level: 1 })).toHaveText(headline!);
  await result.locator('summary', { hasText: 'Details' }).click();
  await expect(result.locator('[data-what-if-step]')).toHaveCount(0);
  // The family graph has the same size after the what-if as before it.
  await expect(result.locator('[data-what-if-graph]')).toHaveText(
    /^Copy, with the rule book loaded: \d+ nodes, \d+ relationships\. Family graph before: (\d+) nodes, (\d+) relationships\. After: \1 nodes, \2 relationships\.$/);
  await expectAccessibleFromTop(page, testInfo);

  await result.getByRole('button', { name: 'Hide what-if result' }).click();
  await expect(result).toHaveCount(0);
});

// The first try with the panel's own choices answers: the latest death, taken away. Taking away
// J. J. Reed's 1899 death instead would stop on whether he outlived Rachel Norman Reed.
test("the what-if's first try with its own choices answers, and a changed share moves in", async ({ page }) => {
  await page.goto('./#/?asof=1920-12-31');
  await expectReady(page);
  const panel = whatIf(page);
  await panel.locator('summary').click();
  await expect(panel.getByRole('combobox', { name: 'Person' }).locator('option:checked')).toHaveText('Rachel Norman Reed (1920)');
  await expect(panel.getByRole('combobox', { name: 'Change' }).locator('option:checked')).toHaveText('No recorded death');
  await panel.getByRole('button', { name: 'Try it' }).click();
  const result = panel.getByRole('region', { name: 'What-if result' });
  await expect(result.getByRole('status')).toHaveText('9 owners change on December 31, 1920.');
  const arriving = result.locator('[data-what-if-owner="jc-reed"] td').last();
  await expect.poll(() => arriving.evaluate((cell) => getComputedStyle(cell).animationName)).toBe('what-if-arrive');
  // The what-if value wipes in from nothing to its whole cell, inside the cell.
  const wipe = await arriving.evaluate((cell) => cell.getAnimations()
    .map((animation) => (animation.effect as KeyframeEffect).getKeyframes().map(({ clipPath }) => String(clipPath))));
  expect(wipe).toHaveLength(1);
  expect(wipe[0][0]).toMatch(/^inset\(0(px)? 100% 0(px)? 0(px)?\)$/);
  expect(wipe[0].at(-1)).toMatch(/^inset\(0(px)?\)$/);
  await expect(result.locator('[data-what-if-owner="jc-reed"] td').first()).toHaveCSS('color', 'rgb(79, 87, 84)');

  // The newest law answers for her too, with the same shares, and says so.
  await panel.getByRole('combobox', { name: 'Change' }).selectOption({ label: 'Under another law' });
  await expect(panel.getByRole('combobox', { name: 'Law for deaths' }).locator('option:checked')).toHaveText('2022 to today');
  await panel.getByRole('button', { name: 'Try it' }).click();
  await expect(result.getByRole('status')).toHaveText('Same shares under this law on December 31, 1920.');
  await expect(result.locator('tr[data-changed]')).toHaveCount(0);
});

test('a changed share does not move for a reader who asks for less motion', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.goto('./#/?asof=1920-12-31');
  await expectReady(page);
  const panel = whatIf(page);
  await panel.locator('summary').click();
  await panel.getByRole('button', { name: 'Try it' }).click();
  const result = panel.getByRole('region', { name: 'What-if result' });
  await expect(result.locator('tr[data-changed]')).toHaveCount(9);
  await expect(result.locator('[data-what-if-owner="jc-reed"] td').last()).toHaveCSS('animation-name', 'none');
});

test('a what-if that moves a death within the same law changes no share, and shows the statute for each', async ({ page }) => {
  await page.goto('./#/?asof=1920-12-31');
  await expectReady(page);
  await whatIf(page).locator('summary').click();
  await tryIt(page, 'Rachel Norman Reed (1920)', ['1921-06-01']);
  const result = whatIf(page).getByRole('region', { name: 'What-if result' });
  await expect(result.getByRole('heading', { level: 3 })).toHaveText('If Rachel Norman Reed died on June 1, 1921');
  await expect(result.getByRole('status')).toHaveText('No share changes on June 1, 1921.');
  await expect(result.locator('tr[data-changed]')).toHaveCount(0);
  await expect(result.locator('[data-what-if-owner="jc-reed"] > *')).toHaveText(['J. C. Reed', '5/8', '5/8']);
  await expect(result.locator('.what-if-tag')).toHaveCount(0);

  await result.locator('summary', { hasText: 'Details' }).click();
  const step = result.locator('[data-what-if-step="dj-norman"]');
  await expect(step).toContainText('a son of Rachel Norman Reed by her first marriage 1/4.');
  await expect(step.getByRole('link', { name: 'Source' })).toHaveAttribute('href', /^https:\/\//);
  await expect(result.locator('[data-what-if-step]')).toHaveCount(8);

  // Typing another date takes the June 1 answer away until it is tried.
  await whatIf(page).getByLabel('Date of death').fill('1921-07-01');
  await expect(result).toHaveCount(0);
});

test('a what-if that makes someone an heir works out their recorded death too', async ({ page }) => {
  await page.goto('./#/?asof=1920-12-31');
  await expectReady(page);
  await whatIf(page).locator('summary').click();
  // Dying in 1900, Rachel Norman Reed leaves a share to her daughter Elizabeth, who died in 1902.
  // Elizabeth's death is then worked out as well, so her five children hold what they hold in the
  // record, and nothing is left open.
  await tryIt(page, 'Rachel Norman Reed (1920)', ['1900-06-01']);
  const result = whatIf(page).getByRole('region', { name: 'What-if result' });
  await expect(result.getByRole('status')).toHaveText('No share changes on December 31, 1920.');
  await expect(result.locator('[data-what-if-owner="elizabeth-norman-reed"]')).toHaveCount(0);
  await expect(result.locator('.what-if-tag', { hasText: 'Estate not worked out' })).toHaveCount(0);
});

test('a what-if that leaves land with someone whose estate the record does not work out says so', async ({ page }) => {
  await page.goto('./#/?family=gigger-v-white&asof=1994-12-31');
  await expectReady(page);
  await whatIf(page).locator('summary').click();
  // The record lists no settlement of the husband's 1994 death, so his 1/4 stays open.
  await tryIt(page, 'the decedent (mother of the appellants) (1988)', ['1988-01-01', '1988-12-31']);
  const result = whatIf(page).getByRole('region', { name: 'What-if result' });
  await expect(result.getByRole('status'))
    .toHaveText('No share changes on December 31, 1994. 1 estate is not worked out in the what-if.');
  const husband = result.locator('[data-what-if-owner="gigger-husband"]');
  await expect(husband.locator('td')).toHaveText(['1/4 Estate not worked out', '1/4 Estate not worked out']);
  // His share is open before and in the what-if, and no one else's is.
  await expect(result.locator('.what-if-tag', { hasText: 'Estate not worked out' })).toHaveCount(2);
  // His death is not in the court record, so there is no code to give: it says so.
  await expect(result.getByRole('list', { name: 'Why estates are not worked out' }).getByRole('listitem'))
    .toHaveText(["The court record does not work out her husband (stepfather of her children)'s estate."]);
});

test("a what-if says why a later death it could not work out was refused, in the engine's own words for this family", async ({ page }, testInfo) => {
  await page.goto('./#/?family=jones-v-alexander');
  await expectReady(page);
  await whatIf(page).locator('summary').click();
  // Mollie Nunnally's death moved within its own 1924 range: her daughter's 1950 death is still
  // refused, for the record's own two reasons.
  await tryIt(page, 'Mollie Nunnally (1924)', ['1924-01-01', '1924-12-31']);
  const result = whatIf(page).getByRole('region', { name: 'What-if result' });
  await expect(result.locator('[data-what-if-owner="nunnally-daughter"] td')).toHaveText(['1/3 Estate not worked out', '1/3 Estate not worked out']);
  // The record's refused death keeps its own reasons, which name her husband: the catalogue's
  // sentence would call him a widow.
  const jones = JSON.parse(readFileSync(new URL('../../../data/export/jones-v-alexander.json', import.meta.url), 'utf8')) as {
    to_settle: { death: string; codes: string[]; messages: string[] };
  };
  expect(jones.to_settle.death).toBe('nunnally-daughter');
  expect(jones.to_settle.codes).toEqual(['spouse_not_covered', 'election_unknown']);
  const daughter = 'a daughter of Mollie Nunnally (the wife who died in 1950)';
  const reasons = result.getByRole('list', { name: 'Why estates are not worked out' }).getByRole('listitem');
  await expect(reasons).toHaveText(jones.to_settle.messages.map((message) => `The death of ${daughter} is not worked out: ${message}.`));
  expect((await reasons.allInnerTexts()).join(' ')).not.toMatch(/\bwidow(?!s\b)/i);
  expect(copy.refusals.find(({ code }) => code === 'election_unknown')!.reason).toContain('widow');
  // The codes themselves stay off the main result, in its Details, each once.
  await expect(result.locator('ul.what-if-open code')).toHaveCount(0);
  const listed = result.locator('.what-if-details [data-code-list]');
  await expect(result.locator('.what-if-details')).not.toHaveAttribute('open');
  await expect(listed).toBeHidden();
  await result.locator('summary', { hasText: 'Details' }).click();
  await expect(listed).toBeVisible();
  await expect(listed.locator('code')).toHaveText(['spouse_not_covered', 'election_unknown']);
  await expectAccessibleFromTop(page, testInfo);
});

test('an estate already open before the what-if is marked in the Before share', async ({ page }) => {
  await page.goto('./#/?family=gigger-v-white');
  await expectReady(page);
  await whatIf(page).locator('summary').click();
  // The record works out the decedent's 1988 estate only; her husband died in 1994 holding 1/4.
  await tryIt(page, 'the decedent (mother of the appellants) (1988)');
  const result = whatIf(page).getByRole('region', { name: 'What-if result' });
  await expect(result.getByRole('status')).toHaveText('5 owners change on December 31, 1994.');
  const husband = result.locator('[data-what-if-owner="gigger-husband"] td');
  await expect(husband).toHaveText(['1/4 Estate not worked out', 'No share']);
  await expect(result.locator('[data-what-if-owner="gigger-decedent"] td')).toHaveText(['No share', '1/1']);
});

test('a what-if the law cannot work out is refused, with its reason', async ({ page }, testInfo) => {
  await page.goto('./#/?asof=1920-12-31');
  await expectReady(page);
  await whatIf(page).locator('summary').click();
  // Before J. J. Reed's death, he would be her surviving husband, and the 1863 law covers widows.
  await tryIt(page, 'Rachel Norman Reed (1920)', ['1897-06-01']);
  const refusal = whatIf(page).getByRole('alert');
  await expect(whatIf(page).getByRole('heading', { level: 3 })).toHaveText('If Rachel Norman Reed died on June 1, 1897');
  await expect(refusal.locator('strong')).toContainText('What if stopped');
  await expect(refusal.locator('code').first()).toHaveText('spouse_not_covered');
  // The engine's own words, which name him, stand in for the catalogue's and a separate name.
  await expect(refusal.getByText('This rule era covers widows only; J. J. Reed is not recorded as one.')).toBeVisible();
  await expect(refusal.getByText('About J. J. Reed')).toHaveCount(0);
  await expect(whatIf(page).getByRole('region', { name: 'What-if result' })).toHaveCount(0);
  await expectAccessibleFromTop(page, testInfo);
  await refusal.getByRole('button', { name: 'Dismiss' }).click();
  await expect(whatIf(page).getByRole('alert')).toHaveCount(0);
  await expect(whatIf(page).getByRole('heading', { level: 3 })).toHaveCount(0);
});

test('a family with no worked-out death has no what-if', async ({ page }) => {
  await page.goto('./#/?family=bell-v-carter');
  await expectReady(page);
  await expect(page.getByRole('heading', { level: 1 })).toBeVisible();
  await expect(whatIf(page)).toHaveCount(0);
});

// Gigger v. White: the record works out the decedent's 1988 estate under the 1985 law. Under the
// 1998 law her husband takes at least a third. A hypothetical, not what happened.
test('a what-if under another law shows whose share changes, with the statute for each', async ({ page }, testInfo) => {
  await page.goto('./#/?family=gigger-v-white');
  await expectReady(page);
  const headline = await page.getByRole('heading', { level: 1 }).textContent();
  const panel = whatIf(page);
  await panel.locator('summary').click();
  await panel.getByRole('combobox', { name: 'Change' }).selectOption({ label: 'Under another law' });
  // Every era but the 1985 law the record used, newest first, by the years each was in force. The
  // two the engine would refuse to settle under go last, each with why.
  const law = panel.getByRole('combobox', { name: 'Law for deaths' });
  await expect(law.locator('option')).toHaveText(['2022 to today', '1998 to 2022', '1982 to 1985', '1969 to 1982',
    '1863 to 1968', '1968 to 1969 (start date disputed)', 'Before 1863 (not verified)']);
  await expect(law.locator('option:checked')).toHaveText('2022 to today');
  await law.selectOption({ label: '1998 to 2022' });
  await panel.getByRole('button', { name: 'Try it' }).click();

  const result = panel.getByRole('region', { name: 'What-if result' });
  await expect(result.getByRole('heading', { level: 3 }))
    .toHaveText('If the law for deaths 1998 to 2022 applied to the decedent (mother of the appellants)');
  await expect(result.getByRole('status'))
    .toHaveText('4 owners change on December 31, 1994. 1 estate is not worked out in the what-if.');
  await expect(result.locator('[data-what-if-owner="gigger-husband"] td'))
    .toHaveText(['1/4 Estate not worked out', '1/3 Estate not worked out']);
  for (const child of ['gigger-daughter-1', 'gigger-daughter-2', 'gigger-son']) {
    await expect(result.locator(`[data-what-if-owner="${child}"] td`)).toHaveText(['1/4', '2/9']);
  }
  await expect(result.locator('tr[data-changed]')).toHaveCount(4);

  // Each share rests on the 1998 law's own statute line and source.
  await result.locator('summary', { hasText: 'Details' }).click();
  await expect(result.getByText(/^the decedent \(mother of the appellants\)'s estate, worked out under O\.C\.G\.A\. § 53-2-1/))
    .toBeVisible();
  await expect(result.locator('[data-what-if-step]')).toHaveCount(4);
  const husband = result.locator('[data-what-if-step="gigger-husband"]');
  await expect(husband).toContainText('her husband (stepfather of her children) 1/3.');
  await expect(husband.getByRole('link', { name: 'Source' })).toHaveAttribute('href', /^https:\/\//);
  await expectAccessibleFromTop(page, testInfo);
  // The family's own land does not move.
  await expect(page.getByRole('heading', { level: 1 })).toHaveText(headline!);
});

test('a law that does not cover the surviving spouse is refused, with its reason', async ({ page }) => {
  await page.goto('./#/?family=gigger-v-white');
  await expectReady(page);
  const panel = whatIf(page);
  await panel.locator('summary').click();
  await panel.getByRole('combobox', { name: 'Change' }).selectOption({ label: 'Under another law' });
  await panel.getByRole('combobox', { name: 'Law for deaths' }).selectOption({ label: '1982 to 1985' });
  await panel.getByRole('button', { name: 'Try it' }).click();
  await expect(panel.getByRole('heading', { level: 3 }))
    .toHaveText('If the law for deaths 1982 to 1985 applied to the decedent (mother of the appellants)');
  const refusal = panel.getByRole('alert');
  await expect(refusal.locator('strong')).toContainText('What if stopped');
  await expect(refusal.locator('code').first()).toHaveText('spouse_not_covered');
  await expect(refusal.getByText('This rule era covers widows only; her husband (stepfather of her children) is not recorded as one.'))
    .toBeVisible();
  await expect(panel.getByRole('region', { name: 'What-if result' })).toHaveCount(0);
});

// Jones v. Alexander: the record refuses the 1950 estate because the law then covered a widow only,
// and her husband survived her. Only another law can change that death. A hypothetical.
test('a death the record refused for its law can be tried under another law only', async ({ page }) => {
  await page.goto('./#/?family=jones-v-alexander');
  await expectReady(page);
  const panel = whatIf(page);
  await panel.locator('summary').click();
  const person = panel.getByRole('combobox', { name: 'Person' });
  await expect(person.locator('option')).toHaveText(['Mollie Nunnally (1924)',
    'a daughter of Mollie Nunnally (the wife who died in 1950) (1950)']);
  await person.selectOption({ label: 'a daughter of Mollie Nunnally (the wife who died in 1950) (1950)' });
  const change = panel.getByRole('combobox', { name: 'Change' });
  await expect(change.locator('option')).toHaveText(['Under another law']);
  // The record used no era for this death, so every era is offered.
  const law = panel.getByRole('combobox', { name: 'Law for deaths' });
  await expect(law.locator('option')).toHaveCount(8);
  await law.selectOption({ label: '2022 to today' });
  await panel.getByRole('button', { name: 'Try it' }).click();

  const result = panel.getByRole('region', { name: 'What-if result' });
  await expect(result.getByRole('heading', { level: 3 }))
    .toHaveText('If the law for deaths 2022 to today applied to a daughter of Mollie Nunnally (the wife who died in 1950)');
  await expect(result.locator('[data-what-if-owner="nunnally-daughter"] td')).toHaveText(['1/3 Estate not worked out', 'No share']);
  await expect(result.locator('[data-what-if-owner="nunnally-daughter-husband"] td')).toHaveText(['No share', '1/9']);
  await expect(result.locator('[data-what-if-owner="dillard-child-appellee"] td')).toHaveText(['No share', '1/18']);
  // Mollie Nunnally's own estate is the same in both readings.
  await expect(result.locator('[data-what-if-owner="nunnally-child-2"] td')).toHaveText(['1/3', '1/3']);

  // Under the 1863 Code it stops: her husband is no widow. The alert says so in the engine's own
  // words, naming him, and never calls him a widow (the catalogue's election sentence would).
  await law.selectOption({ label: '1863 to 1968' });
  await panel.getByRole('button', { name: 'Try it' }).click();
  const stop = panel.getByRole('alert');
  await expect(stop.locator('strong')).toContainText('What if stopped');
  const husband = 'the husband of that daughter (grantor to B. M. Jones)';
  await expect(stop.getByText(`The record does not say whether ${husband} took dower or a child's part.`)).toBeVisible();
  // A husband has no election under that rule, so the fix says none applies (to_settle.NO_ELECTION_FIX).
  await expect(stop.getByText("No election applies under this rule era, so adding one won't settle this death.")).toBeVisible();
  expect(await stop.innerText()).not.toMatch(/\bwidow(?!s\b)/i);
  await stop.getByRole('button', { name: 'Dismiss' }).click();

  // Back on Mollie Nunnally, the date changes return, and the daughter's result goes.
  await person.selectOption({ label: 'Mollie Nunnally (1924)' });
  await expect(change.locator('option')).toHaveText(['No recorded death', 'Died on another date', 'Under another law']);
  await expect(result).toHaveCount(0);
});

// The Jones panel opens on the 1950 death only another law can change. Until the worker sends the
// laws, Try it can't answer: it says the laws are loading and sends nothing when pressed. A worker
// that hasn't answered in 5 seconds gets "did not load", and laws that arrive after that are taken.
test('a death only another law can change waits for the laws, and says so', async ({ page }) => {
  await page.addInitScript(() => {
    const post = Worker.prototype.postMessage;
    const page = window as unknown as { posted: string[]; releaseLaws?: () => void };
    page.posted = [];
    Worker.prototype.postMessage = function (this: Worker, message: unknown, ...rest: never[]) {
      const kind = String((message as { kind?: string })?.kind);
      page.posted.push(kind);
      if (kind !== 'rule_eras') return post.call(this, message, ...rest);
      page.releaseLaws = () => post.call(this, message, ...rest);
    } as Worker['postMessage'];
  });
  await page.goto('./#/?family=jones-v-alexander');
  await expectReady(page);
  const panel = whatIf(page);
  await panel.locator('summary').click();
  const tryIt = panel.getByRole('button', { name: 'Try it' });
  const status = panel.locator('.what-if-form').getByRole('status');
  await expect(status).toHaveText('Loading the laws.');
  await expect(tryIt).toHaveAttribute('aria-disabled', 'true');
  // Pressed anyway, it sends no what-if to the worker.
  await tryIt.click({ force: true });
  const whatIfs = () => page.evaluate(() => (window as unknown as { posted: string[] }).posted.filter((kind) => kind.startsWith('what_if')));
  expect(await whatIfs()).toEqual([]);
  await expect(status).toHaveText('The laws did not load. Close this panel and open it again.', { timeout: 8_000 });
  await expect(tryIt).toHaveAttribute('aria-disabled', 'true');

  await page.evaluate(() => (window as unknown as { releaseLaws: () => void }).releaseLaws());
  await expect(panel.getByRole('combobox', { name: 'Law for deaths' }).locator('option:checked')).toHaveText('2022 to today');
  await expect(status).toHaveText('');
  await expect(tryIt).toHaveAttribute('aria-disabled', 'false');
  expect(await whatIfs()).toEqual([]);
  await tryIt.click();
  await expect(panel.getByRole('region', { name: 'What-if result' }).getByRole('heading', { level: 3 }))
    .toHaveText('If the law for deaths 2022 to today applied to a daughter of Mollie Nunnally (the wife who died in 1950)');
});

// Brittain Bros. Co. v. Davis: the record refuses J. W. Davis's 1920 estate, because his widow's
// election is not known, so no death in the family is worked out. Under the 2022 law no election is
// needed: the widow takes 1/3 and each of six children 1/9, as the Python engine answers. A
// hypothetical, not what happened.
test('a family with no worked-out death can try its refused death under another law', async ({ page }) => {
  await page.goto('./#/?family=brittain-bros-v-davis');
  await expectReady(page);
  const panel = whatIf(page);
  await panel.locator('summary').click();
  await expect(panel.getByRole('combobox', { name: 'Person' }).locator('option')).toHaveText(['J. W. Davis (1920)']);
  await expect(panel.getByRole('combobox', { name: 'Change' }).locator('option')).toHaveText(['Under another law']);
  const law = panel.getByRole('combobox', { name: 'Law for deaths' });
  await expect(law.locator('option')).toHaveCount(8);
  await law.selectOption({ label: '2022 to today' });
  await panel.getByRole('button', { name: 'Try it' }).click();

  const result = panel.getByRole('region', { name: 'What-if result' });
  await expect(result.getByRole('heading', { level: 3 })).toHaveText('If the law for deaths 2022 to today applied to J. W. Davis');
  await expect(result.locator('[data-what-if-owner="jw-davis"] td')).toHaveText(['1/1 Estate not worked out', 'No share']);
  await expect(result.locator('[data-what-if-owner="mary-h-davis-widow"] td')).toHaveText(['No share', '1/3']);
  for (const child of ['davis-daughter-1', 'davis-daughter-2', 'davis-daughter-3', 'davis-daughter-4', 'jc-davis', 'wt-davis-petitioner']) {
    await expect(result.locator(`[data-what-if-owner="${child}"] td`)).toHaveText(['No share', '1/9']);
  }

  // Picking another law takes the 2022 answer away until it is tried.
  await law.selectOption({ label: '1998 to 2022' });
  await expect(result).toHaveCount(0);
});

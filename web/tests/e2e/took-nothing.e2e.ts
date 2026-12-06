import { readFileSync } from 'node:fs';
import { expect, test, type Page } from '@playwright/test';
import { fillOwnFamily } from './own-family-fixture';
import { expectAccessible, expectReady } from './privacy';

// The CLI's own "took nothing" lines (web/scripts/left-out-lines.py); the page starts each with a capital.
const cli = JSON.parse(readFileSync(new URL('../fixtures/left-out.json', import.meta.url), 'utf8')) as Record<string, Record<string, string[]>>;
const shown = (line: string) => line.charAt(0).toUpperCase() + line.slice(1);
const family = (page: Page) => page.getByRole('region', { name: 'Family', exact: true });
// Reed's recorded settlements: what each death writes to the graph, by name.
const reed = JSON.parse(readFileSync(new URL('../../../data/export/reed-v-norman.json', import.meta.url), 'utf8')) as {
  facts: { people: { id: string; name: string }[] };
  deaths: { person: string; era: string; shares: { heir: string; num: string; den: string }[] }[];
};
const reedName = (id: string) => reed.facts.people.find((person) => person.id === id)!.name;
const summary = (person: string) => {
  const { shares } = reed.deaths.find((death) => death.person === person)!;
  return `Written in this tab's replay: 1 SETTLED_UNDER, ${shares.length} PASSED_TO. Shares add to 1/1.`;
};
const receipt = (person: string) => {
  const { era, shares } = reed.deaths.find((death) => death.person === person)!;
  return [`(${reedName(person)})-[:SETTLED_UNDER]->(${era})`,
    ...shares.map(({ heir, num, den }) => `(${reedName(person)})-[:PASSED_TO ${num}/${den}]->(${reedName(heir)})`)].join('\n');
};

test("the family chart marks who took nothing at the step's death, in the CLI's words", async ({ page }, testInfo) => {
  await page.goto('./');
  await expectReady(page);
  // Reed opens on 1920, Rachel Norman Reed's death: what it wrote to the graph, then who took nothing.
  const step = family(page).locator('[data-step-death="rachel-norman-reed"]');
  await expect(step.locator('> p').first()).toHaveText("At Rachel Norman Reed's death");
  await expect(step.locator('[data-write-summary]')).toHaveText(summary('rachel-norman-reed'));
  // The writes themselves wait one press deeper.
  const writes = step.locator('details.write-receipt-details');
  await expect(writes).not.toHaveAttribute('open');
  await writes.locator('summary').click();
  // Shown, one write to a line, as written.
  await expect(step.locator('[data-write-receipt]')).toBeVisible();
  expect(await step.locator('[data-write-receipt]').evaluate((element) => element.textContent)).toBe(receipt('rachel-norman-reed'));
  const at = family(page).locator('[data-took-nothing-at="rachel-norman-reed"]');
  await expect(at.locator('li')).toHaveText(cli['reed-v-norman']['rachel-norman-reed'].map(shown));
  // Each mark says why in a few words: both died before Rachel Norman Reed.
  for (const person of ['elizabeth-norman-reed', 'jj-reed']) {
    const mark = family(page).locator(`[data-person="${person}"] [data-took-nothing-mark]`);
    await expect(mark).toHaveText('Died first');
    await expect(mark).toHaveAttribute('data-took-nothing-mark', 'died_before');
  }
  await expect(family(page).locator('[data-took-nothing-mark]')).toHaveCount(2);
  await expectAccessible(page, testInfo);

  // A step back, at J. J. Reed's death, everyone in the record took a share or was not yet a relative.
  await page.getByRole('button', { name: 'Previous death', exact: true }).click();
  await expect(page.getByRole('slider', { name: 'Year' })).toHaveValue('1899');
  expect(cli['reed-v-norman']['jj-reed']).toEqual([]);
  await expect(family(page).locator('[data-took-nothing-at]')).toHaveCount(0);
  await expect(family(page).locator('[data-took-nothing-mark]')).toHaveCount(0);
  // Its write is still shown: J. J. Reed's rule and the two shares it passed.
  await expect(family(page).locator('[data-write-summary]')).toHaveText([summary('jj-reed')]);
  expect(await family(page).locator('[data-write-receipt]').evaluate((element) => element.textContent)).toBe(receipt('jj-reed'));
});

test("Jones's 1924 step names the four whose line Mollie Nunnally's daughter took", async ({ page }) => {
  await page.goto('./#/?family=jones-v-alexander');
  await expectReady(page);
  const at = family(page).locator('[data-took-nothing-at="mollie-nunnally"]');
  await expect(at.locator('li')).toHaveText(cli['jones-v-alexander']['mollie-nunnally'].map(shown));
  // The daughter, closer in the line, took it: each of the four cards says so.
  const marks = family(page).locator('[data-took-nothing-mark]');
  await expect(marks).toHaveText(Array(4).fill('Closer heir took it'));
  for (const mark of await marks.all()) await expect(mark).toHaveAttribute('data-took-nothing-mark', 'line_taken_by_closer');
  // The marked cards are exactly the people the step's list names, whose lines match the CLI's above.
  const listed = await at.locator('li').evaluateAll((items) => items.map((item) => item.getAttribute('data-took-nothing')).sort());
  const marked = await family(page).locator('[data-person]:has([data-took-nothing-mark])')
    .evaluateAll((cards) => cards.map((card) => card.getAttribute('data-person')).sort());
  expect(listed).toHaveLength(4);
  expect(marked).toEqual(listed);
  // Two children share one recorded name, so each write carries the child's id and stays distinct.
  const writes = family(page).locator('[data-write-receipt="mollie-nunnally"]');
  const lines = (await writes.evaluate((element) => element.textContent ?? '')).split('\n');
  const child = 'another child of Mollie Nunnally (not named)';
  expect(lines.filter((line) => line.includes(child))).toEqual([
    `(Mollie Nunnally)-[:PASSED_TO 1/3]->(${child} [nunnally-child-2])`,
    `(Mollie Nunnally)-[:PASSED_TO 1/3]->(${child} [nunnally-child-3])`,
  ]);
});

test('a heir added by an edit, born after the death, is not listed as taking nothing at it', async ({ page }) => {
  await page.goto('./');
  await expectReady(page);
  await page.getByRole('button', { name: 'Edit family' }).click();
  const sheet = page.getByRole('dialog', { name: 'Edit family' });
  await sheet.getByLabel('Name or role').fill('Born 1922');
  await sheet.getByLabel('Parent', { exact: true }).selectOption('jc-reed');
  await sheet.getByLabel('Birth date').fill('1922-01-01');
  await sheet.getByRole('combobox', { name: /^Is Born 1922 a birth child/ }).selectOption('yes');
  await sheet.getByRole('button', { name: 'Save and replay' }).click();
  await expect(family(page).locator('[data-person]', { hasText: 'Born 1922' })).toHaveCount(1);
  // Still on Rachel Norman Reed's 1920 death, the list is the CLI's two lines and no more.
  const at = family(page).locator('[data-took-nothing-at="rachel-norman-reed"]');
  await expect(at.locator('li')).toHaveText(cli['reed-v-norman']['rachel-norman-reed'].map(shown));
});

test('a private family marks who took nothing at its own death', async ({ page }) => {
  await page.goto('./');
  await expectReady(page);
  const { name, eligibility } = await fillOwnFamily(page, ' T');
  // A second child, who died before the parent, took nothing.
  const heirs = page.getByRole('group', { name: 'Heirs', exact: true });
  await heirs.getByRole('button', { name: 'Add an heir' }).click();
  const row = heirs.getByRole('group', { name: 'Heir 3', exact: true });
  await row.getByLabel('Name or role').fill(name('Earlier child'));
  await row.getByRole('combobox', { name: 'Survival evidence' }).selectOption('died');
  await row.getByLabel('Evidence date').fill('2005-01-01');
  await page.getByRole('button', { name: 'Add a child link' }).click();
  const link = page.getByRole('group', { name: 'Child link 2', exact: true });
  await link.getByRole('combobox', { name: 'Child', exact: true }).selectOption({ label: name('Earlier child') });
  await link.getByRole('combobox', { name: 'Parent', exact: true }).selectOption({ label: name('Parent') });
  await link.getByRole('combobox', { name: /^Is / }).selectOption('yes');
  await eligibility.selectOption('yes');
  await page.getByRole('button', { name: 'Work out shares', exact: true }).click();
  await expect(page.getByRole('list', { name: /^Owners of the tract on / })).toBeVisible();
  await expect(family(page).locator('[data-took-nothing-at] li'))
    .toHaveText([`Took nothing: ${name('Earlier child')} (died before this death, 2005-01-01)`]);
  await expect(family(page).locator('[data-took-nothing-mark]')).toHaveCount(1);
});

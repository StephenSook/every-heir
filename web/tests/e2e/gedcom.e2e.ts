import { readdirSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { expect, test, type BrowserContext, type Locator, type Page, type Request } from '@playwright/test';
import reed from '../../../data/export/reed-v-norman.json' with { type: 'json' };
import { expectAccessible, expectReady, openMenuAction } from './privacy';

const fixture = fileURLToPath(new URL('../../src/gedcom/sample/reed-v-norman.ged', import.meta.url));
const importLabel = 'Import GEDCOM file';
const reviewTitle = 'Review GEDCOM draft';
const { facts } = reed;
const opening = facts.held[0];
const holder = facts.people.find(({ id }) => id === opening.person)!;
const tract = facts.tracts.find(({ id }) => id === opening.tract)!;
const share = `${opening.num}/${opening.den}`;

// The page's own built files an import may fetch, by name: the reader's chunk, and the font files
// axe's checks can load (a face the page never draws). Read from the build these tests serve.
const built = readdirSync(fileURLToPath(new URL('../../dist/assets/', import.meta.url)));
const readerChunks = built.filter((name) => /^gedcom-import-[\w-]+\.js$/.test(name));
const fontFiles = built.filter((name) => /\.woff2?$/.test(name));
// Headers whose value can differ between two plain requests for the page's own files: who asked
// (checked below to be one of the page's own URLs) and the browser's scheduling hint.
const varying = new Set(['referer', 'priority']);

// Every request after the page was ready is checked, none dropped: each is a GET with no body for
// the reader's chunk (at most once) or a page font, at its exact built URL, and every header but
// those two is one the browser sent, with the same value, for the page's own first script or font
// before the import. (A request the service worker answers lists fewer headers, which carry less.)
// The file and the family stay in the tab.
async function expectOwnFilesOnly(page: Page, requests: Request[], before: Request[]) {
  expect(readerChunks).toHaveLength(1);
  const reader = new URL(`assets/${readerChunks[0]}`, page.url()).href;
  const allowed = new Set([reader, ...fontFiles.map((name) => new URL(`assets/${name}`, page.url()).href)]);
  const fixed = (headers: Record<string, string>) => Object.fromEntries(Object.entries(headers).filter(([name]) => !varying.has(name)));
  const baseline = async (path: RegExp) => {
    const first = before.find((request) => path.test(new URL(request.url()).pathname));
    if (!first) throw new Error(`No request for ${path} before the import to compare with.`);
    return fixed(await first.allHeaders());
  };
  const script = await baseline(/\/assets\/index-[\w-]+\.js$/);
  const font = await baseline(/\.woff2$/);
  const origin = new URL(page.url()).origin;
  for (const request of requests) {
    const url = request.url();
    expect(allowed.has(url), url).toBe(true);
    expect(request.method(), url).toBe('GET');
    expect(request.postDataBuffer(), url).toBeNull();
    const headers = await request.allHeaders();
    const expected = url === reader ? script : font;
    expect(Object.fromEntries(Object.entries(fixed(headers)).filter(([name, value]) => expected[name] !== value)), url).toEqual({});
    // An empty referer (a request the service worker answers, in Chromium) names nobody.
    if (headers.referer) {
      const from = new URL(headers.referer);
      expect(`${from.origin} ${from.search}${from.hash}`, url).toBe(`${origin} `);
    }
  }
  expect(requests.filter((request) => request.url() === reader).length).toBeLessThanOrEqual(1);
}

async function startFamily(page: Page) {
  await page.goto('./');
  await expectReady(page);
  await page.getByRole('button', { name: 'Start your own family', exact: true }).click();
  await expect(page.getByRole('button', { name: 'Work out shares' })).toBeEnabled();
  return page.locator('.own-family > form');
}

async function privateState(page: Page, context: BrowserContext) {
  return {
    ...(await page.evaluate(async () => ({
      local: { ...localStorage }, session: { ...sessionStorage }, databases: await indexedDB.databases(),
    }))),
    cookies: await context.cookies(),
  };
}

test('reviews the Reed GEDCOM and fills the form only when added', async ({ page, context }, testInfo) => {
  const requests: Request[] = [];
  context.on('request', (request) => requests.push(request));
  const form = await startFamily(page);
  await form.getByLabel('First holder share').fill('');
  const stored = await privateState(page, context);
  const ready = requests.length;
  const picker = page.getByLabel(importLabel, { exact: true });
  await picker.setInputFiles(fixture);

  const review = page.getByRole('dialog', { name: reviewTitle });
  await expect(review.getByRole('heading', { name: reviewTitle })).toBeFocused();
  // Its heading is set in the display face, like the page's own headings.
  const font = (element: Element) => getComputedStyle(element).fontFamily;
  expect(await review.getByRole('heading', { name: reviewTitle }).evaluate(font))
    .toBe(await page.getByRole('heading', { level: 1 }).first().evaluate(font));
  await expect(review.getByText('This file has 11 people, 1 marriage, 10 child links and 3 deaths.', { exact: true })).toBeVisible();
  await expect(review.getByRole('heading', { name: 'What the file did not say' })).toBeVisible();
  await expect(review.locator('.gedcom-missing li')).toHaveText([
    'Who first held the land, its name and their share. Answer below.',
    'Whether each child can inherit from each parent. The form asks.',
    "Any choice a widow made about her share. The form asks when the law needs it.",
  ]);
  await expect(review.getByText(holder.name, { exact: true })).toBeVisible();
  await expect(review.getByText('J. J. Reed and Rachel Norman Reed', { exact: true })).toBeVisible();
  await expect(review.getByText('J. C. Reed is a child of J. J. Reed', { exact: true })).toBeVisible();
  await expectAccessible(page, testInfo);
  await page.evaluate(() => document.fonts.ready.then(() => undefined));

  await review.getByLabel('Who first held the land?').selectOption('@JJ-REED@');
  await review.getByLabel('What is the name of the land?').fill(tract.name);
  await review.getByLabel('What share did the first holder own?', { exact: false }).fill(share);
  await expect(form.getByLabel('First holder', { exact: true })).toHaveValue('');
  await expect(form.getByLabel('Tract name')).toHaveValue('');
  await expect(form.getByLabel('First holder share')).toHaveValue('');

  await review.getByRole('button', { name: 'Add to form' }).click();
  await expect(review).toHaveCount(0);
  await expect(picker).toHaveValue('');
  await expect(form.getByLabel('First holder', { exact: true })).toHaveValue(holder.name);
  await expect(form.getByLabel('Tract name')).toHaveValue(tract.name);
  await expect(form.getByLabel('First holder share')).toHaveValue(share);
  await expect(form.getByLabel('Date of death or range')).toHaveValue(`${holder.died_from} to ${holder.died_to}`);
  await expect(form.getByLabel('Name or role')).toHaveCount(facts.people.length - 1);
  await expect(form.getByLabel('Surviving spouse').locator('option:checked')).toHaveText('Rachel Norman Reed');
  await expect(form.locator('select[name^="eligibility-"]')).toHaveCount(facts.child_of.length);
  await expect(form.locator('select[name^="eligibility-"]').first()).toHaveValue('');
  expect(await privateState(page, context)).toEqual(stored);
  await expectOwnFilesOnly(page, requests.slice(ready), requests.slice(0, ready));
});

test('the menu opens the same picker and Cancel keeps the current family', async ({ page, context }) => {
  const requests: Request[] = [];
  context.on('request', (request) => requests.push(request));
  const form = await startFamily(page);
  await form.getByRole('button', { name: 'Try the 1899 court death' }).click();
  await form.getByLabel("Widow's election").selectOption('child_part');
  const values = () => form.locator('input:not([type="file"]), select').evaluateAll((fields) =>
    fields.map((field) => (field as HTMLInputElement | HTMLSelectElement).value));
  const before = await values();
  const stored = await privateState(page, context);
  const ready = requests.length;

  const [chooser] = await Promise.all([page.waitForEvent('filechooser'), openMenuAction(page, importLabel)]);
  expect(await chooser.element().getAttribute('aria-label')).toBe(importLabel);
  await chooser.setFiles(fixture);
  const review = page.getByRole('dialog', { name: reviewTitle });
  await expect(review.getByRole('heading', { name: reviewTitle })).toBeFocused();
  await review.getByLabel('What is the name of the land?').fill(tract.name);
  await review.getByRole('button', { name: 'Cancel', exact: true }).click();

  await expect(review).toHaveCount(0);
  await expect(page.getByRole('button', { name: 'Menu', exact: true })).toBeFocused();
  await expect(page.getByLabel(importLabel, { exact: true })).toHaveValue('');
  expect(await values()).toEqual(before);
  expect(await privateState(page, context)).toEqual(stored);
  await expectOwnFilesOnly(page, requests.slice(ready), requests.slice(0, ready));
});

// The sample is the Reed court family, so worked out with the court record's own answers it gives
// the built-in family's owners and shares on its latest date.
test('the sample GEDCOM opens the Reed family, fetches nothing, and settles to the court shares', async ({ page, context }, testInfo) => {
  const requests: Request[] = [];
  context.on('request', (request) => requests.push(request));
  const form = await startFamily(page);
  const stored = await privateState(page, context);
  const ready = requests.length;
  const sample = page.getByRole('button', { name: 'Try a sample GEDCOM file', exact: true });
  await sample.click();
  const review = page.getByRole('dialog', { name: reviewTitle });
  await expect(review.getByRole('heading', { name: reviewTitle })).toBeFocused();
  await expect(review.getByText(holder.name, { exact: true })).toBeVisible();
  await expectAccessible(page, testInfo);
  await review.getByRole('button', { name: 'Cancel', exact: true }).click();
  await expect(review).toHaveCount(0);
  await expect(sample).toBeFocused();

  await sample.click();
  await review.getByLabel('Who first held the land?').selectOption('@JJ-REED@');
  await review.getByLabel('What is the name of the land?').fill(tract.name);
  await review.getByLabel('What share did the first holder own?', { exact: false }).fill(share);
  await review.getByRole('button', { name: 'Add to form' }).click();
  await expect(review).toHaveCount(0);
  await expect(form.getByLabel('First holder', { exact: true })).toHaveValue(holder.name);
  expect(await privateState(page, context)).toEqual(stored);
  await expectOwnFilesOnly(page, requests.slice(ready), requests.slice(0, ready));
  await expectCourtShares(page, form);
});

// The court record names each linked child as an heir, and the widow's choice of a child's part.
async function expectCourtShares(page: Page, form: Locator) {
  const eligibility = form.locator('select[name^="eligibility-"]');
  await expect(eligibility).toHaveCount(facts.child_of.length);
  for (const select of await eligibility.all()) await select.selectOption('yes');
  await form.getByLabel("Widow's election").selectOption('child_part');
  await page.getByRole('button', { name: 'Work out shares', exact: true }).click();
  const latest = Object.keys(reed.expected).sort().at(-1)!;
  const expected = reed.expected[latest as keyof typeof reed.expected];
  const rows = page.locator('.land-owners [data-owner]');
  await expect(rows).toHaveCount(expected.length, { timeout: 20_000 });
  const owners: Record<string, string> = {};
  for (const row of await rows.all()) {
    owners[(await row.locator('.land-owner-name').innerText()).trim()] = (await row.locator('strong').innerText()).trim();
  }
  expect(owners).toEqual(Object.fromEntries(expected.map(({ owner, num, den }) =>
    [facts.people.find(({ id }) => id === owner)!.name, `${num}/${den}`])));
}

// The sample is Reed v. Norman, a Georgia case, so it opens as Georgia whatever state the map chose.
test('the sample GEDCOM opens as Georgia after the map chose New York, and settles to the court shares', async ({ page }) => {
  await page.goto('./#/?start=own&state=NY');
  await expectReady(page);
  const form = page.locator('.own-family > form');
  const state = form.getByRole('combobox', { name: 'State', exact: true });
  await expect(state).toHaveValue('NY');
  await page.getByRole('button', { name: 'Try a sample GEDCOM file', exact: true }).click();
  const review = page.getByRole('dialog', { name: reviewTitle });
  await review.getByLabel('Who first held the land?').selectOption('@JJ-REED@');
  await review.getByLabel('What is the name of the land?').fill(tract.name);
  await review.getByLabel('What share did the first holder own?', { exact: false }).fill(share);
  await review.getByRole('button', { name: 'Add to form' }).click();
  await expect(review).toHaveCount(0);
  await expect(form.getByLabel('First holder', { exact: true })).toHaveValue(holder.name);
  await expect(state).toHaveValue('GA');
  await expectCourtShares(page, form);
});

// Small test inputs, not family records: a holder who died in 2000 and one child.
function smallGedcom(childBirth: string) {
  return Buffer.from([
    '0 HEAD', '1 GEDC', '2 VERS 5.5.1',
    '0 @A@ INDI', '1 NAME Test /Holder/', '1 DEAT', '2 DATE 1 JAN 2000',
    '0 @C@ INDI', '1 NAME Test /Child/', '1 BIRT', `2 DATE ${childBirth}`,
    '0 @F@ FAM', '1 HUSB @A@', '1 CHIL @C@',
    '0 TRLR', '',
  ].join('\n'));
}

// A birth is never a day known alive: the review asks for one, and the imported family settles.
test('an imported living heir with an exact birth is asked for a day known alive, and the family settles', async ({ page }) => {
  const form = await startFamily(page);
  await page.getByLabel(importLabel, { exact: true })
    .setInputFiles({ name: 'small.ged', mimeType: 'text/plain', buffer: smallGedcom('1 JAN 1960') });
  const review = page.getByRole('dialog', { name: reviewTitle });
  const alive = review.getByLabel('When did you last know Test Child was alive?', { exact: false });
  await expect(alive).toBeVisible();
  await review.getByLabel('Who first held the land?').selectOption('@A@');
  await review.getByLabel('What is the name of the land?').fill('Test land');
  await review.getByLabel('What share did the first holder own?', { exact: false }).fill('1/1');
  await alive.fill('2010-01-01');
  await review.getByRole('button', { name: 'Add to form' }).click();
  await expect(review).toHaveCount(0);
  await form.locator('select[name^="eligibility-"]').selectOption('yes');
  await page.getByRole('button', { name: 'Work out shares', exact: true }).click();
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('1 owner. Smallest share 1/1.', { timeout: 20_000 });
  await expect(page.locator('.land-owners [data-owner]')).toHaveText(['Test Child 1/1']);
});

// A child born after the parent's death is not entered as an heir who outlived them.
test('an imported child born after the holder died stops the import and names both people', async ({ page }) => {
  const form = await startFamily(page);
  await page.getByLabel(importLabel, { exact: true })
    .setInputFiles({ name: 'small.ged', mimeType: 'text/plain', buffer: smallGedcom('1 MAR 2000') });
  const review = page.getByRole('dialog', { name: reviewTitle });
  await review.getByLabel('Who first held the land?').selectOption('@A@');
  await review.getByLabel('What is the name of the land?').fill('Test land');
  await review.getByLabel('What share did the first holder own?', { exact: false }).fill('1/1');
  await review.getByLabel('When did you last know Test Child was alive?', { exact: false }).fill('2010-01-01');
  await review.getByRole('button', { name: 'Add to form' }).click();
  await expect(review.getByRole('alert')).toHaveText(
    'Line 8: Test Child may have been born after Test Holder died. The family form cannot keep birth dates, so it cannot work out that share.');
  await expect(form.getByLabel('First holder', { exact: true })).toHaveValue('');
  await expect(form.getByLabel('Name or role')).toHaveCount(0);
});

// A death the file gives only approximately comes through with no date, and the form names it.
test('an imported death with no exact date or range is listed, then marked in the form', async ({ page }) => {
  const form = await startFamily(page);
  const text = smallGedcom('1 JAN 1960').toString().replace('0 @F@ FAM', '1 DEAT\n2 DATE ABT 2005\n0 @F@ FAM');
  await page.getByLabel(importLabel, { exact: true })
    .setInputFiles({ name: 'small.ged', mimeType: 'text/plain', buffer: Buffer.from(text) });
  const review = page.getByRole('dialog', { name: reviewTitle });
  await expect(review.locator('.gedcom-missing li')).toContainText(['When Test Child died. The file says ABT 2005. Enter it in the form.']);
  // A death with no date is not asked for a day known alive.
  await expect(review.getByLabel('When did you last know Test Child was alive?', { exact: false })).toHaveCount(0);
  await review.getByLabel('Who first held the land?').selectOption('@A@');
  await review.getByLabel('What is the name of the land?').fill('Test land');
  await review.getByLabel('What share did the first holder own?', { exact: false }).fill('1/1');
  await review.getByRole('button', { name: 'Add to form' }).click();
  await expect(review).toHaveCount(0);
  const date = form.getByLabel('Evidence date');
  await expect(date).toHaveValue('');
  await form.locator('select[name^="eligibility-"]').selectOption('yes');
  await page.getByRole('button', { name: 'Work out shares', exact: true }).click();
  await expect(date).toHaveAttribute('aria-invalid', 'true');
  await expect(form.getByRole('alert').filter({ hasText: 'Choose the survival evidence and its date for each heir.' })).toBeVisible();
});

// A GEDCOM file names no state, so its family keeps the state the land was started in. A saved
// Georgia family file names no state land either, and it still opens as Georgia.
test('an imported GEDCOM keeps the state chosen on the map, and a Georgia family file opens as Georgia', async ({ page }) => {
  await page.goto('./#/?start=own&state=NY');
  await expectReady(page);
  const form = page.locator('.own-family > form');
  const state = form.getByRole('combobox', { name: 'State', exact: true });
  await expect(state).toHaveValue('NY');
  // Small test inputs, not family records: a holder who died in 2020, a spouse and a child.
  const text = [
    '0 HEAD', '1 GEDC', '2 VERS 5.5.1',
    '0 @A@ INDI', '1 NAME Test /Holder/', '1 SEX M', '1 DEAT', '2 DATE 1 JAN 2020',
    '0 @B@ INDI', '1 NAME Test /Spouse/', '1 SEX F', '1 EVEN', '2 TYPE Known alive', '2 DATE 1 JAN 2025',
    '0 @C@ INDI', '1 NAME Test /Child/', '1 EVEN', '2 TYPE Known alive', '2 DATE 1 JAN 2025',
    '0 @F@ FAM', '1 HUSB @A@', '1 WIFE @B@', '1 MARR', '2 DATE 1 JAN 1990', '1 CHIL @C@',
    '0 TRLR', '',
  ].join('\n');
  await page.getByLabel(importLabel, { exact: true })
    .setInputFiles({ name: 'small.ged', mimeType: 'text/plain', buffer: Buffer.from(text) });
  const review = page.getByRole('dialog', { name: reviewTitle });
  await review.getByLabel('Who first held the land?').selectOption('@A@');
  await review.getByLabel('What is the name of the land?').fill('Test land');
  await review.getByLabel('What share did the first holder own?', { exact: false }).fill('1/1');
  await review.getByRole('button', { name: 'Add to form' }).click();
  await expect(review).toHaveCount(0);
  await expect(form.getByLabel('First holder', { exact: true })).toHaveValue('Test Holder');
  await expect(state).toHaveValue('NY');
  await expect(form.getByText(/N\.Y\. EPTL § 5-1\.2, which can bar a spouse/)).toBeVisible();

  await form.getByLabel('Open family file').setInputFiles({ name: 'every-heir-family.json', mimeType: 'application/json',
    buffer: Buffer.from(JSON.stringify({ format: 'every-heir-family', version: 1, holder: 'Parent', tract: 'Home tract',
      share: '1/1', death: '2010-05-01', heirs: [], marriages: [], children: [], electionAnswer: '' })) });
  await expect(form.getByLabel('First holder', { exact: true })).toHaveValue('Parent');
  await expect(state).toHaveValue('GA');
});

// The reader's chunk is held, then fails, by routing it here, so the service worker is kept out.
test.describe('while the reader loads', () => {
  test.use({ serviceWorkers: 'block' });

  test('the form stays usable, the status says so, and a failed load puts focus back', async ({ page }) => {
    let release = () => {};
    const held = new Promise<void>((resolve) => { release = resolve; });
    await page.route(/\/assets\/gedcom-import-[\w-]+\.js$/, async (route) => {
      await held;
      await route.abort();
    });
    const form = await startFamily(page);
    const sample = page.getByRole('button', { name: 'Try a sample GEDCOM file', exact: true });
    await sample.click();
    const loading = form.getByRole('status').filter({ hasText: 'Loading the family tree reader' });
    await expect(loading).toBeVisible();
    const tract = form.getByLabel('Tract name');
    await tract.fill('Typed while it loads');
    release();
    const failed = form.getByRole('alert').filter({ hasText: 'reader' });
    await expect(failed).toHaveText('The family tree reader could not load. Save your family file, reload the page and try again.');
    // Someone who moved on to a field keeps their place.
    await expect(tract).toBeFocused();
    await expect(loading).toHaveCount(0);
    await expect(tract).toHaveValue('Typed while it loads');
    // Someone still at the button is left there.
    await sample.click();
    await expect(failed).toBeVisible();
    await expect(sample).toBeFocused();
  });

  test('an import still loading holds Work out shares, so the review that opens is not lost', async ({ page }) => {
    let release = () => {};
    const held = new Promise<void>((resolve) => { release = resolve; });
    await page.route(/\/assets\/gedcom-import-[\w-]+\.js$/, async (route) => {
      await held;
      await route.continue();
    });
    const form = await startFamily(page);
    // A family that would settle: the 1899 court death with the widow's recorded choice.
    await form.getByRole('button', { name: 'Try the 1899 court death' }).click();
    await form.getByLabel("Widow's election").selectOption('child_part');
    await page.getByRole('button', { name: 'Try a sample GEDCOM file', exact: true }).click();
    await expect(form.getByRole('status').filter({ hasText: 'Loading the family tree reader' })).toBeVisible();
    const workOut = page.getByRole('button', { name: 'Work out shares', exact: true });
    await expect(workOut).toBeDisabled();
    // Enter in a field doesn't start working out shares either.
    await form.getByLabel('Tract name').press('Enter');
    release();
    const review = page.getByRole('dialog', { name: reviewTitle });
    await review.getByLabel('What is the name of the land?').fill('Kept while nothing settles');
    await page.waitForTimeout(1500);
    await expect(review.getByLabel('What is the name of the land?')).toHaveValue('Kept while nothing settles');
    await expect(page.getByRole('heading', { level: 1 })).toHaveText(/start your own family/i);
  });
});

// The privacy check itself fails a request for the reader's exact URL that carries data in a header.
test('the request check fails a reader request whose headers differ from the page\'s own', async ({ page, context }) => {
  const requests: Request[] = [];
  context.on('request', (request) => requests.push(request));
  await startFamily(page);
  const ready = requests.length;
  const reader = new URL(`assets/${readerChunks[0]}`, page.url()).href;
  await page.evaluate((url) => fetch(url, { headers: { 'Accept-Language': 'en-US-x-reed' } }).then(() => undefined), reader);
  await expect.poll(() => requests.length).toBeGreaterThan(ready);
  const sent = requests.slice(ready);
  expect(sent.map((request) => request.url())).toEqual([reader]);
  let failure = '';
  await expectOwnFilesOnly(page, sent, requests.slice(0, ready)).catch((error: unknown) => { failure = String(error); });
  expect(failure).toContain('accept-language');
});

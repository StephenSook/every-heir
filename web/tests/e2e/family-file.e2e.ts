import { readFile } from 'node:fs/promises';
import { expect, test, type Locator, type Page, type Request } from '@playwright/test';
import type { FamilyFileValues } from '../../src/ui/family-file';
import { landRows } from './edit-fixture';
import { expectAccessibleFromTop, expectReady } from './privacy';

const familyFields = ['First holder', 'Tract name', 'First holder share', 'Date of death or range'] as const;

async function startFamily(page: Page) {
  await expectReady(page);
  await page.getByRole('button', { name: 'Start your own family', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Start your own family', exact: true })).toBeVisible();
  return page.locator('.own-family form');
}

async function expectForm(form: Locator, saved: FamilyFileValues, { election = true } = {}) {
  const values = [saved.holder, saved.tract, saved.share, saved.death];
  for (const [index, label] of familyFields.entries()) {
    await expect(form.getByLabel(label, { exact: true })).toHaveValue(values[index]);
  }
  await expect(form.getByRole('group', { name: /^Heir \d+$/ })).toHaveCount(saved.heirs.length);
  for (const [index, heir] of saved.heirs.entries()) {
    const row = form.getByRole('group', { name: `Heir ${index + 1}`, exact: true });
    await expect(row.getByLabel('Name or role')).toHaveValue(heir.name);
    await expect(row.getByLabel('Survival evidence')).toHaveValue(heir.evidence);
    await expect(row.getByLabel('Evidence date')).toHaveValue(heir.day);
  }
  await expect(form.getByRole('group', { name: /^Marriage \d+$/ })).toHaveCount(saved.marriages.length);
  for (const [index, marriage] of saved.marriages.entries()) {
    const row = form.getByRole('group', { name: `Marriage ${index + 1}`, exact: true });
    await expect(row.getByLabel('Surviving spouse').locator('option:checked')).toHaveText(saved.heirs[marriage.spouse - 1].name);
    const partner = marriage.partner === undefined ? saved.holder : saved.heirs[marriage.partner - 1].name;
    await expect(row.getByLabel('Married to').locator('option:checked')).toHaveText(partner);
    await expect(row.getByLabel("Spouse's sex")).toHaveValue(marriage.sex);
  }
  await expect(form.getByRole('group', { name: /^Child link \d+$/ })).toHaveCount(saved.children.length);
  for (const [index, link] of saved.children.entries()) {
    const row = form.getByRole('group', { name: `Child link ${index + 1}`, exact: true });
    // A label wrapping a select also holds the option text, so match the combobox by its name.
    const child = link.child === 'first-holder' ? saved.holder : saved.heirs[link.child - 1].name;
    await expect(row.getByRole('combobox', { name: 'Child', exact: true }).locator('option:checked')).toHaveText(child);
    const parent = link.parent === 'first-holder' ? saved.holder : saved.heirs[link.parent - 1].name;
    await expect(row.getByRole('combobox', { name: 'Parent', exact: true }).locator('option:checked')).toHaveText(parent);
    await expect(row.getByRole('combobox', { name: /^Is / })).toHaveValue(link.eligible);
  }
  // The form asks the widow's election only when the first holder's death needs it.
  if (election) await expect(form.getByLabel("Widow's election")).toHaveValue(saved.electionAnswer);
  else await expect(form.getByLabel("Widow's election")).toHaveCount(0);
}

async function ownerShares(page: Page, death: string) {
  const owners = landRows(page);
  await expect(owners).toBeVisible();
  await expect(owners).toHaveAttribute('data-holdings-asof', death.split(' to ').at(-1)!);
  const rows = owners.getByRole('listitem');
  await expect(rows.first()).toBeVisible();
  return (await rows.allTextContents()).sort();
}

test('a saved and reopened 1899 family keeps the 1920 death range', async ({ page }, testInfo) => {
  await page.goto('./');
  const form = await startFamily(page);
  await form.getByRole('button', { name: 'Try the 1899 court death' }).click();
  await form.getByLabel("Widow's election").selectOption('child_part');
  const [download] = await Promise.all([page.waitForEvent('download'), form.getByRole('button', { name: 'Save family file' }).click()]);
  const contents = await readFile(await download.path());
  const saved = JSON.parse(contents.toString('utf8')) as FamilyFileValues;
  // The file keeps Rachel Norman Reed's range from the record, and the whole file is the one written
  // from the Reed export by web/tests/fixtures/family-file-roundtrip.py.
  expect(saved.heirs.find(({ name }) => name === 'Rachel Norman Reed')).toEqual(
    { name: 'Rachel Norman Reed', evidence: 'died', day: '1920-01-01', died_to: '1920-12-31' });
  const shared = JSON.parse(await readFile(new URL('../fixtures/family-file-roundtrip.json', import.meta.url), 'utf8')) as { file: object };
  expect(saved).toEqual(shared.file);

  await page.reload();
  await startFamily(page);
  await form.getByLabel('Open family file').setInputFiles({ name: 'every-heir-family.json', mimeType: 'application/json', buffer: contents });
  await expect(form.locator('[data-death-range]')).toHaveText(
    ['Died between January 1, 1920 and December 31, 1920, as the record gives it. Changing the date makes it exact.']);
  await expectAccessibleFromTop(page, testInfo);
  // The worker refuses a date inside the range for this family (court-example-range.test.ts).
  await form.getByRole('button', { name: 'Work out shares', exact: true }).click();
  await expect(landRows(page)).toBeVisible();
});

test('saves and opens the 1899 family with the same fields and shares', async ({ context, page }) => {
  const requests: Request[] = [];
  context.on('request', (request) => requests.push(request));
  const storage = () => page.evaluate(() => ({ local: { ...localStorage }, session: { ...sessionStorage } }));
  await page.goto('./');
  const form = await startFamily(page);
  const ready = requests.length;
  const stored = await storage();
  await form.getByRole('button', { name: 'Try the 1899 court death' }).click();
  await form.getByLabel("Widow's election").selectOption('child_part');

  const save = form.getByRole('button', { name: 'Save family file' });
  const open = form.getByLabel('Open family file');
  // The line beside the button says what the file holds before anyone saves it.
  const fileNote = "This file lists your family's owners. Keep it private, and share it only with your lawyer.";
  await expect(save).toHaveAccessibleDescription(fileNote);
  await expect(form.getByText(fileNote, { exact: true })).toBeVisible();
  for (const control of [save, open]) {
    const bounds = await control.boundingBox();
    expect(Math.round((bounds?.width ?? 0) * 100) / 100).toBeGreaterThanOrEqual(44);
    expect(Math.round((bounds?.height ?? 0) * 100) / 100).toBeGreaterThanOrEqual(44);
  }
  const [download] = await Promise.all([page.waitForEvent('download'), save.click()]);
  expect(download.suggestedFilename()).toBe('every-heir-family.json');
  const contents = await readFile(await download.path());
  const saved = JSON.parse(contents.toString('utf8')) as FamilyFileValues;
  expect(saved).toMatchObject({ format: 'every-heir-family', version: 1, electionAnswer: 'child_part' });
  await expectForm(form, saved);
  // Saving goes to a download, not to the network or browser storage.
  expect(requests.slice(ready).map((request) => request.url()).filter((url) => !url.startsWith('blob:'))).toEqual([]);
  expect(await storage()).toEqual(stored);
  // Opening a file replaces the example, so the help line stops naming the court record.
  const help = page.locator('.own-family > p').first();
  await expect(help).toHaveText(/^Filled from the 1899 court record\./);
  await form.getByLabel('First holder share').fill('1/2');
  await open.setInputFiles({ name: 'every-heir-family.json', mimeType: 'application/json', buffer: contents });
  await expectForm(form, saved);
  // The privacy notice at the top already says how to keep a family, so no help line repeats it.
  await expect(help).toHaveCount(0);

  const workOut = form.getByRole('button', { name: 'Work out shares', exact: true });
  await workOut.click();
  const before = await ownerShares(page, saved.death);

  await page.reload();
  await startFamily(page);
  await expect(form.getByLabel('First holder', { exact: true })).toHaveValue('');
  const savedFile = { name: 'every-heir-family.json', mimeType: 'application/json', buffer: contents };
  const reopened = requests.length;
  const storedAfterReload = await storage();
  await open.setInputFiles(savedFile);
  await expectForm(form, saved);
  expect(requests.slice(reopened).map((request) => request.url())).toEqual([]);
  expect(await storage()).toEqual(storedAfterReload);

  await form.getByLabel("Widow's election").selectOption('dower');
  await form.getByRole('button', { name: 'Add an heir' }).click();
  await open.setInputFiles(savedFile);
  await expect(form.getByRole('group', { name: /^Heir \d+$/ })).toHaveCount(saved.heirs.length);
  await expect(form.getByLabel("Widow's election")).toHaveValue('child_part');

  await expect(landRows(page)).toHaveCount(0);
  await workOut.click();
  expect(await ownerShares(page, saved.death)).toEqual(before);
});

test('changes the 1899 family in memory and works out the shares again', async ({ page, context }) => {
  const { file } = JSON.parse(await readFile(new URL('../fixtures/family-file-roundtrip.json', import.meta.url), 'utf8')) as {
    file: FamilyFileValues;
  };
  const requests: string[] = [];
  context.on('request', (request) => requests.push(request.url()));
  const storage = async () => ({
    ...(await page.evaluate(async () => ({
      local: { ...localStorage }, session: { ...sessionStorage }, databases: await indexedDB.databases(),
    }))),
    cookies: await context.cookies(),
  });
  await page.goto('./');
  const form = await startFamily(page);
  const share = form.getByLabel('First holder share');
  await expect(share).toHaveValue('1/1');
  await expect.poll(() => page.evaluate(() => Boolean(navigator.serviceWorker.controller))).toBe(true);
  const stored = await storage();
  const ready = requests.length;

  await form.getByRole('button', { name: 'Try the 1899 court death' }).click();
  const entered = { ...file, share: file.share.replace('/', ' / ') };
  await share.fill(entered.share);
  await form.getByLabel("Widow's election").selectOption(entered.electionAnswer);
  const submit = form.getByRole('button', { name: 'Work out shares', exact: true });
  await submit.click();
  const before = await ownerShares(page, entered.death);

  await page.getByRole('button', { name: 'Change this family', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Start your own family', exact: true })).toBeFocused();
  await expectForm(form, entered);
  await expect(form.locator('[data-death-range]')).toHaveText(/^Died between January 1, 1920 and December 31, 1920/);
  const [firstDay] = entered.death.split(' to ');
  await form.getByLabel('Date of death or range').fill(firstDay);
  await submit.click();
  expect(await ownerShares(page, firstDay)).toEqual(before);

  await page.getByRole('button', { name: 'Start another family', exact: true }).click();
  for (const label of familyFields) {
    await expect(form.getByLabel(label, { exact: true })).toHaveValue(label === 'First holder share' ? '1/1' : '');
  }
  await expect(form.getByRole('group', { name: /^(Heir|Marriage|Child link) \d+$/ })).toHaveCount(0);
  expect(requests.slice(ready)).toEqual([]);
  expect(await storage()).toEqual(stored);
});

test('refuses the wrong format and keeps the form defaults', async ({ page }) => {
  await page.goto('./');
  const form = await startFamily(page);
  await form.getByLabel('Open family file').setInputFiles({
    name: 'other.json', mimeType: 'application/json',
    buffer: Buffer.from(JSON.stringify({ format: 'other', version: 1, holder: 'Other holder' })),
  });

  const alert = form.getByRole('alert');
  await expect(alert).toHaveCount(1);
  await expect(alert).toHaveText('This file is not an Every Heir family file.');
  for (const label of familyFields) {
    await expect(form.getByLabel(label, { exact: true })).toHaveValue(label === 'First holder share' ? '1/1' : '');
  }
  await expect(form.getByRole('group', { name: /^(Heir|Marriage|Child link) \d+$/ })).toHaveCount(0);
  await expect(form.getByLabel("Widow's election")).toHaveCount(0);
});

test("a saved and reopened family keeps the heir a spouse married", async ({ page }) => {
  await page.goto('./');
  const form = await startFamily(page);
  await form.getByLabel('First holder', { exact: true }).fill('Holder');
  await form.getByLabel('Tract name').fill('Home tract');
  await form.getByLabel('First holder share').fill('1/1');
  await form.getByLabel('Date of death or range').fill('2001-03-01');
  for (const [index, [role, evidence, day]] of [['Son', 'died', '2005-06-01'], ['Son widow', 'alive', '2012-01-01']].entries()) {
    await form.getByRole('button', { name: 'Add an heir' }).click();
    const row = form.getByRole('group', { name: `Heir ${index + 1}`, exact: true });
    await row.getByLabel('Name or role').fill(role);
    await row.getByRole('combobox', { name: 'Survival evidence' }).selectOption(evidence);
    await row.getByLabel('Evidence date').fill(day);
  }
  await form.getByRole('button', { name: 'Add a marriage' }).click();
  const marriage = form.getByRole('group', { name: 'Marriage 1', exact: true });
  await expect(marriage.getByLabel('Married to').locator('option:checked')).toHaveText('Holder');
  await marriage.getByLabel('Married to').selectOption({ label: 'Son' });
  await marriage.getByLabel('Surviving spouse').selectOption({ label: 'Son widow' });
  await marriage.getByLabel("Spouse's sex").selectOption('F');
  const [download] = await Promise.all([page.waitForEvent('download'), form.getByRole('button', { name: 'Save family file' }).click()]);
  const contents = await readFile(await download.path());
  const saved = JSON.parse(contents.toString('utf8')) as FamilyFileValues;
  expect(saved.marriages).toEqual([{ spouse: 2, sex: 'F', partner: 1 }]);

  await page.reload();
  await startFamily(page);
  await form.getByLabel('Open family file').setInputFiles({ name: 'every-heir-family.json', mimeType: 'application/json', buffer: contents });
  // A 2001 death with no widow of the first holder asks no election.
  await expectForm(form, saved, { election: false });
});

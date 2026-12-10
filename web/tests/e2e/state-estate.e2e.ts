import { readFileSync } from 'node:fs';
import { readFile } from 'node:fs/promises';
import { expect, test, type Page } from '@playwright/test';
import type { FamilyFileValues } from '../../src/ui/family-file';
import { expectReady } from './privacy';
import { expectPhoneWidth } from './state-form-fixture';

const { examples } = JSON.parse(readFileSync(new URL('../../../vectors/states.json', import.meta.url), 'utf8')) as {
  examples: {
    id: string;
    as_of: string;
    family: {
      people: { id: string; name: string; born: string; died?: string; alive_on?: string }[];
      holdings: { tract: string; tract_name: string }[];
    };
    expected: Record<string, { owners: Record<string, string> }>;
  }[];
};
const usualShares = /usual land shares/;
const parentList = /parents who could inherit entered, each with a child link/;
const fiveDays = /at least five days/;

function vector(id: string) {
  const example = examples.find((example) => example.id === id);
  if (!example) throw new Error(`Missing state vector ${id}`);
  const [holding] = example.family.holdings;
  const people = new Map(example.family.people.map((person) => [person.id, person]));
  const owners = Object.entries(example.expected[holding.tract].owners)
    .map(([person, share]) => `${people.get(person)!.name} ${share}`).sort();
  return { people, tractName: holding.tract_name, asOf: example.as_of, owners };
}

async function openForm(page: Page) {
  await page.goto('./#/?start=own');
  await expectReady(page);
  return page.locator('.own-family form');
}

test('North Carolina names the missing estate answer and then matches the Python vector', async ({ page, browserName }) => {
  const form = await openForm(page);
  const example = vector('nc-spouse-one-line');
  const owner = example.people.get('owner')!;
  const first = form.getByRole('group', { name: 'Land and first holder' });
  await first.getByLabel('First holder', { exact: true }).fill(owner.name);
  await first.getByLabel('Tract name').fill(example.tractName);
  const death = first.getByLabel('Date of death or range');
  await death.fill(owner.died!);
  await first.getByRole('combobox', { name: 'State', exact: true }).selectOption('NC');
  await first.getByLabel('Birth year or date').fill(owner.born);

  for (const [index, id] of ['spouse', 'child'].entries()) {
    const relative = example.people.get(id)!;
    await form.getByRole('button', { name: 'Add an heir' }).click();
    const row = form.getByRole('group', { name: `Heir ${index + 1}`, exact: true });
    await row.getByLabel('Name or role').fill(relative.name);
    await row.getByLabel('Survival evidence').selectOption('alive');
    await row.getByLabel('Evidence date').fill(relative.alive_on!);
    await row.getByLabel('Birth year or date').fill(relative.born);
  }
  await form.getByRole('button', { name: 'Add a marriage' }).click();
  await form.getByLabel('Surviving spouse').selectOption({ label: 'Spouse' });
  await form.getByLabel("Spouse's sex").selectOption('F');
  await form.getByRole('button', { name: 'Add a child link' }).click();
  const link = form.getByRole('group', { name: 'Child link 1' });
  await link.getByRole('combobox', { name: 'Child', exact: true }).selectOption({ label: 'Child' });
  await link.getByRole('combobox', { name: 'Parent', exact: true }).selectOption({ label: owner.name });
  await link.getByLabel(/^Is /).selectOption('yes');
  const complete = first.getByLabel(/later generations listed/);
  await complete.selectOption('yes');
  const rights = first.getByLabel(usualShares);
  await expect(rights).toHaveValue('');
  await expect(form.getByLabel(usualShares)).toHaveCount(1);
  await expect(form.getByLabel(parentList)).toHaveCount(0);
  await expect(form.getByLabel(fiveDays)).toHaveCount(0);
  await complete.focus();
  await page.keyboard.press('Tab');
  await expect(rights).toBeFocused();
  await expectPhoneWidth(page);

  const land = page.locator('.state-land');
  const tract = land.getByRole('region', { name: example.tractName });
  const shares = tract.locator('.state-owners h3');
  await form.getByRole('button', { name: 'Work out shares' }).click();
  await expect(tract.getByText('state_special_rights_unresolved', { exact: true })).toBeVisible();
  await expect(tract.getByText(/answer the question about the usual land shares/i)).toBeVisible();
  await expect(shares).toHaveCount(0);
  await land.getByRole('button', { name: 'Change this family' }).click();
  await rights.selectOption('yes');
  await form.getByRole('button', { name: 'Work out shares' }).click();
  await land.getByLabel('Date to check').fill(example.asOf);
  await land.getByRole('button', { name: 'Check date' }).click();
  await expect(land.locator('.state-as-of')).toHaveText('Shares on December 1, 2026');
  await expect(shares).toHaveCount(example.owners.length);
  for (const name of example.owners) await expect(tract.getByRole('heading', { name, exact: true })).toBeVisible();
  await expect(tract.getByRole('heading', { name: 'How the shares divide' })).toBeVisible();
  const method = tract.getByRole('link', { name: 'N.C. G.S. § 29-16(a)(1)-(5)', exact: true });
  await expect(method).toHaveAttribute('href',
    'https://www.ncleg.gov/EnactedLegislation/Statutes/PDF/BySection/Chapter_29/GS_29-16.pdf');
  await expect(tract.getByText(/To determine the share of each surviving child/)).toBeVisible();
  await tract.locator('.state-owners a').last().focus();
  await page.keyboard.press(browserName === 'webkit' ? 'Alt+Tab' : 'Tab');
  await expect(method).toBeFocused();
  await expectPhoneWidth(page);

  await land.getByRole('button', { name: 'Change this family' }).click();
  await expect(rights).toHaveValue('yes');
  await death.fill(`${owner.died} to 2026-06-02`);
  await expect(rights).toHaveValue('');
  await expect(complete).toHaveValue('yes');
});

test('North Carolina asks the estate question again after a surviving spouse is added', async ({ page }) => {
  const form = await openForm(page);
  const example = vector('nc-spouse-one-line');
  const owner = example.people.get('owner')!;
  const first = form.getByRole('group', { name: 'Land and first holder' });
  await first.getByLabel('First holder', { exact: true }).fill(owner.name);
  await first.getByLabel('Tract name').fill(example.tractName);
  await first.getByLabel('Date of death or range').fill('2026-01-01');
  await first.getByRole('combobox', { name: 'State', exact: true }).selectOption('NC');
  await first.getByLabel('Birth year or date').fill(owner.born);
  const addHeir = async (index: number, id: string) => {
    const relative = example.people.get(id)!;
    await form.getByRole('button', { name: 'Add an heir' }).click();
    const row = form.getByRole('group', { name: `Heir ${index}`, exact: true });
    await row.getByLabel('Name or role').fill(relative.name);
    await row.getByLabel('Survival evidence').selectOption('alive');
    await row.getByLabel('Evidence date').fill(relative.alive_on!);
    await row.getByLabel('Birth year or date').fill(relative.born);
  };
  await addHeir(1, 'child');
  await addHeir(2, 'spouse');
  await form.getByRole('button', { name: 'Add a child link' }).click();
  const link = form.getByRole('group', { name: 'Child link 1' });
  await link.getByRole('combobox', { name: 'Child', exact: true }).selectOption({ label: 'Child' });
  await link.getByRole('combobox', { name: 'Parent', exact: true }).selectOption({ label: owner.name });
  await link.getByLabel(/^Is /).selectOption('yes');
  await first.getByLabel(/later generations listed/).selectOption('yes');
  // The answer is given before the marriage is entered, while no spouse survives, where North
  // Carolina reads no spousal right. Only the marriage changes after it.
  const rights = first.getByLabel(usualShares);
  await rights.selectOption('yes');
  await expect(rights).toHaveValue('yes');

  await form.getByRole('button', { name: 'Add a marriage' }).click();
  await form.getByLabel('Surviving spouse').selectOption({ label: 'Spouse' });
  await form.getByLabel("Spouse's sex").selectOption('F');
  await expect(rights).toHaveValue('');
  await expect(first.getByLabel(/later generations listed/)).toHaveValue('yes');

  const land = page.locator('.state-land');
  const tract = land.getByRole('region', { name: example.tractName });
  await form.getByRole('button', { name: 'Work out shares' }).click();
  await expect(tract.getByText('state_special_rights_unresolved', { exact: true })).toBeVisible();
  await expect(tract.locator('.state-owners h3')).toHaveCount(0);
});

test('an empty heir or marriage row added and removed keeps the estate answer', async ({ page }) => {
  const form = await openForm(page);
  const example = vector('nc-spouse-one-line');
  const owner = example.people.get('owner')!;
  const spouse = example.people.get('spouse')!;
  const child = example.people.get('child')!;
  const family: FamilyFileValues = {
    holder: owner.name, tract: example.tractName, share: '1/1', death: owner.died!,
    heirs: [{ name: spouse.name, evidence: 'alive', day: spouse.alive_on! }, { name: child.name, evidence: 'alive', day: child.alive_on! }],
    marriages: [{ spouse: 1, sex: 'F' }], children: [{ child: 2, parent: 'first-holder', eligible: 'yes' }], electionAnswer: '',
    stateLand: {
      primary: { state: 'NC', homestead: [] }, extra: [],
      people: [{ person: 0, born: owner.born, complete: true, rights: true }, { person: 1, born: spouse.born }, { person: 2, born: child.born }],
    },
  };
  await form.getByLabel('Open family file').setInputFiles({ name: 'family.json', mimeType: 'application/json',
    buffer: Buffer.from(JSON.stringify({ format: 'every-heir-family', version: 1, ...family })) });
  const rights = form.getByRole('group', { name: 'Land and first holder' }).getByLabel(usualShares);
  await expect(rights).toHaveValue('yes');
  await form.getByRole('button', { name: 'Add an heir' }).click();
  await form.getByRole('group', { name: 'Heir 3', exact: true }).getByRole('button', { name: 'Remove heir' }).click();
  await form.getByRole('button', { name: 'Add a marriage' }).click();
  await form.getByRole('group', { name: 'Marriage 2' }).getByRole('button', { name: 'Remove marriage' }).click();
  await form.getByRole('button', { name: 'Add a child link' }).click();
  await form.getByRole('group', { name: 'Child link 2' }).getByRole('button', { name: 'Remove child link' }).click();
  await expect(rights).toHaveValue('yes');
});

test('reopening the same family file still clears the estate answer on the next fact change', async ({ page }) => {
  const form = await openForm(page);
  const example = vector('nc-spouse-one-line');
  const owner = example.people.get('owner')!;
  const spouse = example.people.get('spouse')!;
  const child = example.people.get('child')!;
  // The spouse died before the holder in the file, so no spouse survives when the answer is given.
  const family: FamilyFileValues = {
    holder: owner.name, tract: example.tractName, share: '1/1', death: owner.died!,
    heirs: [{ name: spouse.name, evidence: 'died', day: '2026-05-01' }, { name: child.name, evidence: 'alive', day: child.alive_on! }],
    marriages: [{ spouse: 1, sex: 'F' }], children: [{ child: 2, parent: 'first-holder', eligible: 'yes' }], electionAnswer: '',
    stateLand: {
      primary: { state: 'NC', homestead: [] }, extra: [],
      people: [{ person: 0, born: owner.born, complete: true, rights: true }, { person: 1, born: spouse.born }, { person: 2, born: child.born }],
    },
  };
  const file = form.getByLabel('Open family file');
  const contents = { name: 'family.json', mimeType: 'application/json',
    buffer: Buffer.from(JSON.stringify({ format: 'every-heir-family', version: 1, ...family })) };
  const rights = form.getByRole('group', { name: 'Land and first holder' }).getByLabel(usualShares);
  await file.setInputFiles(contents);
  await expect(rights).toHaveValue('yes');
  await file.setInputFiles(contents);
  await expect(rights).toHaveValue('yes');
  // Now the spouse outlives the holder, which the Yes said nothing about.
  await form.getByRole('group', { name: 'Heir 1', exact: true }).getByLabel('Evidence date').fill('2026-12-01');
  await expect(rights).toHaveValue('');
});

test('Virginia asks for a new estate answer after a tract moves from South Carolina', async ({ page }) => {
  const form = await openForm(page);
  const example = vector('sc-spouse-only');
  const owner = example.people.get('owner')!;
  const spouse = example.people.get('spouse')!;
  const family: FamilyFileValues = {
    holder: owner.name, tract: example.tractName, share: '1/1', death: owner.died!,
    heirs: [{ name: spouse.name, evidence: 'alive', day: spouse.alive_on! }],
    marriages: [{ spouse: 1, sex: 'F' }], children: [], electionAnswer: '',
    stateLand: {
      primary: { state: 'SC', homestead: [] }, extra: [],
      people: [{ person: 0, born: owner.born, complete: true }, { person: 1, born: spouse.born }],
    },
  };
  await form.getByLabel('Open family file').setInputFiles({ name: 'family.json', mimeType: 'application/json',
    buffer: Buffer.from(JSON.stringify({ format: 'every-heir-family', version: 1, ...family })) });
  const first = form.getByRole('group', { name: 'Land and first holder' });
  const state = first.getByRole('combobox', { name: 'State', exact: true });
  const rights = first.getByLabel(usualShares);
  const complete = first.getByLabel(/later generations listed/);
  const workOut = form.getByRole('button', { name: 'Work out shares' });
  const land = page.locator('.state-land');
  const tract = land.getByRole('region', { name: example.tractName });
  const change = land.getByRole('button', { name: 'Change this family' });
  const spouseShare = tract.getByRole('heading', { name: example.owners[0], exact: true });
  const refusal = tract.getByText('va_ordinary_shares_unconfirmed', { exact: true });

  await expect(state).toHaveValue('SC');
  await rights.selectOption('yes');
  await workOut.click();
  await expect(tract.getByText('South Carolina', { exact: true })).toBeVisible();
  await expect(spouseShare).toBeVisible();
  await change.click();
  await expect(rights).toHaveValue('yes');

  await state.selectOption('VA');
  await expect(rights).toHaveValue('');
  await expect(complete).toHaveValue('yes');
  await expectPhoneWidth(page);
  const [download] = await Promise.all([
    page.waitForEvent('download'),
    form.getByRole('button', { name: 'Save family file' }).click(),
  ]);
  const saved = JSON.parse(await readFile(await download.path(), 'utf8')) as FamilyFileValues;
  expect(saved.stateLand?.primary.state).toBe('VA');
  expect(saved.stateLand?.people.find(({ person }) => person === 0))
    .toStrictEqual({ person: 0, born: owner.born, complete: true });

  await workOut.click();
  await expect(tract.getByText('Virginia', { exact: true })).toBeVisible();
  await expect(refusal).toBeVisible();
  await expect(spouseShare).toHaveCount(0);
  await change.click();
  await expect(rights).toHaveValue('');
  await rights.selectOption('yes');
  await workOut.click();
  await expect(spouseShare).toBeVisible();
  await expect(refusal).toHaveCount(0);
});

test('Alabama needs survival and parent answers on the deceased heir row', async ({ page }) => {
  const form = await openForm(page);
  const example = vector('al-spouse-no-issue-or-parent');
  const owner = example.people.get('owner')!;
  const spouse = example.people.get('spouse')!;
  const firstParent = example.people.get('parent-a')!;
  const secondParent = example.people.get('parent-b')!;
  // Keep the vector's year ranges. The extra tract makes the Alabama holder an heir row in the form.
  const family: FamilyFileValues = {
    holder: firstParent.name, tract: 'Georgia parcel', share: '1/1',
    death: `${firstParent.died}-01-01 to ${firstParent.died}-12-31`,
    heirs: [
      { name: owner.name, evidence: 'died', day: owner.died! },
      { name: spouse.name, evidence: 'alive', day: spouse.alive_on! },
      { name: secondParent.name, evidence: 'died', day: `${secondParent.died}-01-01`, died_to: `${secondParent.died}-12-31` },
    ],
    marriages: [{ partner: 1, spouse: 2, sex: 'F' }],
    children: [{ child: 1, parent: 'first-holder', eligible: 'yes' }, { child: 1, parent: 3, eligible: 'yes' }],
    electionAnswer: '',
    stateLand: {
      primary: { state: 'GA', homestead: [] },
      extra: [{ state: 'AL', homestead: [], name: example.tractName, share: '1/1', holder: 1 }],
      people: [firstParent, owner, spouse, secondParent].map(({ born }, person) => ({ person, born, complete: true })),
    },
  };
  const file = form.getByLabel('Open family file');
  await file.setInputFiles({ name: 'family.json', mimeType: 'application/json',
    buffer: Buffer.from(JSON.stringify({ format: 'every-heir-family', version: 1, ...family })) });
  const row = form.getByRole('group', { name: 'Heir 1', exact: true });
  const rights = row.getByLabel(usualShares);
  const parents = row.getByRole('combobox', {
    name: `Are all of ${owner.name}'s parents who could inherit entered, each with a child link to ${owner.name}?`, exact: true,
  });
  const survival = row.getByLabel(fiveDays);
  const parentNote = row.getByText('A parent counts only with a child link.');
  for (const answer of [rights, parents, survival]) await expect(answer).toHaveValue('');
  await expect(form.getByLabel(usualShares)).toHaveCount(1);
  await expect(form.getByLabel(parentList)).toHaveCount(1);
  await expect(form.getByLabel(fiveDays)).toHaveCount(1);
  await rights.focus();
  await page.keyboard.press('Tab');
  await expect(parents).toBeFocused();
  await expectPhoneWidth(page);

  const land = page.locator('.state-land');
  const tract = land.getByRole('region', { name: example.tractName });
  const workOut = form.getByRole('button', { name: 'Work out shares' });
  const change = land.getByRole('button', { name: 'Change this family' });
  await rights.selectOption('yes');
  await workOut.click();
  await expect(tract.getByText('state_survivorship_unconfirmed', { exact: true })).toBeVisible();
  await expect(tract.getByText(/answer the question about living at least five days/i)).toBeVisible();
  await change.click();
  await survival.selectOption('yes');
  await workOut.click();
  await expect(tract.getByText('al_parents_unconfirmed', { exact: true })).toBeVisible();
  await expect(tract.getByText(/answer the question about the parents/i)).toBeVisible();
  await change.click();
  await parents.selectOption('yes');
  await expect(parentNote).toHaveCount(0);

  const [download] = await Promise.all([
    page.waitForEvent('download'),
    form.getByRole('button', { name: 'Save family file' }).click(),
  ]);
  const contents = await readFile(await download.path());
  await row.getByLabel('Evidence date').fill('2025-06-06');
  for (const answer of [rights, parents, survival]) await expect(answer).toHaveValue('');
  await parents.selectOption('yes');
  await expect(parentNote).toHaveCount(0);
  await form.getByRole('group', { name: 'Child link 2' }).getByRole('button', { name: 'Remove child link' }).click();
  // The Yes was given with that link entered, so it is asked again.
  for (const answer of [rights, parents, survival]) await expect(answer).toHaveValue('');
  await parents.selectOption('yes');
  await expect(parentNote).toBeVisible();
  await expect(parentNote).toHaveText(`No link to ${owner.name} for ${secondParent.name}. A parent counts only with a child link.`);
  await expectPhoneWidth(page);
  await parents.selectOption('no');
  await expect(parentNote).toHaveCount(0);
  await file.setInputFiles({ name: 'answered-family.json', mimeType: 'application/json', buffer: contents });
  for (const answer of [rights, parents, survival]) await expect(answer).toHaveValue('yes');
  await expect(parentNote).toHaveCount(0);
  await workOut.click();
  await expect(tract.locator('.state-owners h3')).toHaveCount(example.owners.length);
  for (const name of example.owners) await expect(tract.getByRole('heading', { name, exact: true })).toBeVisible();
});

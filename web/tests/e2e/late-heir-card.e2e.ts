import { expect, test, type Page } from '@playwright/test';
import { landRows } from './edit-fixture';
import { expectAccessible, expectReady, expectAccessibleFromTop } from './privacy';

// Expected shares are Python Graph.edit's for the same two changes (add_person, then add_child) on
// the family as the court record leaves it.
const question = (parent: string) => `Is Late heir (example) a birth child able to inherit from ${parent}: `
  + "not adopted out, not born outside the marriage without proof, not the parent's killer?";

function shares(page: Page) {
  return landRows(page).locator('[data-owner]').evaluateAll((rows) => rows
    .map((row) => `${row.getAttribute('data-owner')} ${row.getAttribute('data-num')}/${row.getAttribute('data-den')}`).sort());
}

async function open(page: Page, hash: string) {
  await page.goto(`./${hash}`);
  await expectReady(page);
}

async function targetSize(page: Page, phone: boolean) {
  for (const box of await page.locator('[data-add-heir]').evaluateAll((buttons) =>
    buttons.map((button) => button.getBoundingClientRect()).map(({ width, height }) => ({ width, height })))) {
    expect(box.width).toBeGreaterThanOrEqual(phone ? 44 : 24);
    expect(box.height).toBeGreaterThanOrEqual(phone ? 44 : 24);
  }
}

test('a late heir on Elizabeth Norman Reed\'s card splits her line six ways', async ({ page }, testInfo) => {
  await open(page, '#/');
  const phone = testInfo.project.name.endsWith('-phone');
  const before = await shares(page);
  // Offered on the two deaths the record settled and on Elizabeth, whose children take by representation.
  await expect(page.locator('[data-add-heir]')).toHaveCount(3);
  expect(await page.locator('[data-add-heir]').evaluateAll((buttons) => buttons.map((b) => b.getAttribute('data-add-heir')).sort()))
    .toEqual(['elizabeth-norman-reed', 'jj-reed', 'rachel-norman-reed']);
  await targetSize(page, phone);

  const add = page.getByRole('button', { name: 'Add a late heir to Elizabeth Norman Reed', exact: true });
  const dialog = page.getByRole('dialog', { name: 'Add a late heir' });
  await add.click();
  await expect(dialog).toHaveAccessibleDescription(question('Elizabeth Norman Reed'));
  await expectAccessible(page, testInfo);
  await page.keyboard.press('Escape');
  await expect(dialog).toHaveCount(0);
  await expect(add).toBeFocused();
  expect(await shares(page)).toEqual(before);

  await add.click();
  await dialog.getByRole('button', { name: 'Yes', exact: true }).click();
  await expect(landRows(page).locator('[data-owner]')).toHaveCount(9);
  expect(await shares(page)).toEqual(['dj-norman 1/8', 'grandchild-1 1/48', 'grandchild-2 1/48', 'grandchild-3 1/48',
    'grandchild-4 1/48', 'grandchild-5 1/48', 'jb-norman 1/8', 'jc-reed 5/8', 'late-heir-elizabeth-norman-reed 1/48']);
  // One late heir at a time: every card's button goes, and so does the top bar's.
  await expect(page.locator('[data-add-heir]')).toHaveCount(0);
  await expect(page.getByRole('button', { name: 'Late heir added', exact: true })).toBeVisible();
  // The new heir's card and the replay banner fade in; check them once they have.
  await page.evaluate(() => Promise.all(document.getAnimations().map((animation) => animation.finished)));
  // From the top: the edit takes away the court figure lines, the rows get shorter, and the page's
  // scroll can leave an owner row half under the sticky header, which axe counts as a small target.
  await expectAccessibleFromTop(page, testInfo);

  await page.getByRole('button', { name: 'Undo edit', exact: true }).click();
  await expect(landRows(page).locator('[data-owner]')).toHaveCount(8);
  expect(await shares(page)).toEqual(before);
  await expect(page.locator('[data-add-heir]')).toHaveCount(3);
});

test('a late heir on another court family: Roach\'s decedent has seven children at 1/7', async ({ page }, testInfo) => {
  await open(page, '#/?family=roach-v-roach');
  await expect(page.locator('[data-add-heir]')).toHaveCount(1);
  await targetSize(page, testInfo.project.name.endsWith('-phone'));
  await page.getByRole('button', { name: /^Add a late heir to a son of Joseph S\. Roach, Sr\./ }).click();
  await page.getByRole('dialog', { name: 'Add a late heir' }).getByRole('button', { name: 'Yes', exact: true }).click();
  await expect(landRows(page).locator('[data-owner]')).toHaveCount(7);
  expect(await shares(page)).toEqual(['late-heir-roach-decedent 1/7',
    ...[1, 2, 3, 4, 5, 6].map((n) => `roach-child-${n} 1/7`)]);
});

test('the engine refuses a late heir it cannot count, and the shares stay', async ({ page }) => {
  await open(page, '#/?family=gigger-v-white');
  const before = await shares(page);
  await expect(page.locator('[data-add-heir]')).toHaveCount(1);
  await page.locator('[data-add-heir="gigger-decedent"]').click();
  await page.getByRole('dialog', { name: 'Add a late heir' }).getByRole('button', { name: 'Yes', exact: true }).click();
  await expect(page.getByRole('alert').filter({ hasText: 'shares_count_unsettled' })).toBeVisible();
  expect(await shares(page)).toEqual(before);
  await expect(page.locator('[data-add-heir]')).toHaveCount(1);
});

test('No to the question is refused like the top bar\'s late heir', async ({ page }) => {
  await open(page, '#/?family=roach-v-roach');
  const before = await shares(page);
  await page.locator('[data-add-heir="roach-decedent"]').click();
  await page.getByRole('dialog', { name: 'Add a late heir' }).getByRole('button', { name: 'No', exact: true }).click();
  await expect(page.getByRole('alert').filter({ hasText: 'child_not_eligible' })).toBeVisible();
  expect(await shares(page)).toEqual(before);
});

test('a death the record refuses offers no late heir', async ({ page }) => {
  for (const family of ['bell-v-carter', 'brittain-bros-v-davis', 'hughes-v-heard', 'payton-v-johnson']) {
    await open(page, `#/?family=${family}`);
    await expect(page.locator('.family')).toBeVisible();
    await expect(page.locator('[data-add-heir]'), family).toHaveCount(0);
  }
});

test('a question left open closes, and sends nothing, when its card stops offering a late heir', async ({ page }) => {
  await open(page, '#/?asof=1899-12-31');
  await page.evaluate(() => { location.hash = '#/?asof=1920-12-31'; });
  const elizabeth = page.locator('[data-add-heir="elizabeth-norman-reed"]');
  await elizabeth.click();
  const dialog = page.getByRole('dialog', { name: 'Add a late heir' });
  await expect(dialog).toBeVisible();
  // Back to 1899: Elizabeth was alive, so her card has no + and the question closes.
  await page.goBack();
  await expect(page.locator('time').first()).toContainText('1899');
  await expect(dialog).toHaveCount(0);
  await expect(elizabeth).toHaveCount(0);
  await expect(page.getByRole('button', { name: 'Edit family', exact: true })).toBeFocused();
  await expect(page.locator('[data-person^="late-heir-"]')).toHaveCount(0);
});

test('a late heir asked for during the replay stops it and is added', async ({ page }) => {
  await open(page, '#/');
  await page.getByRole('button', { name: 'Replay from 1898', exact: true }).click();
  const jj = page.locator('[data-add-heir="jj-reed"]');
  await expect(jj).toBeVisible({ timeout: 15000 });
  await jj.click();
  await expect(page.getByRole('button', { name: 'Replay from 1898', exact: true })).toBeVisible();
  // A press while the replay's last date is still loading keeps the question open and sends nothing;
  // the next press counts.
  const dialog = page.getByRole('dialog', { name: 'Add a late heir' });
  await expect(async () => {
    if (await dialog.count()) await dialog.getByRole('button', { name: 'Yes', exact: true }).click();
    await expect(page.getByRole('button', { name: 'Late heir added', exact: true })).toBeVisible({ timeout: 1000 });
  }).toPass();
  await expect(page.locator('[data-person^="late-heir-"]')).toHaveCount(1);
  await expect(page.locator('[data-person="late-heir-jj-reed"]')).toHaveCount(1);
});

test('leaving the land closes an open late-heir question, and coming back does not reopen it', async ({ page }) => {
  await open(page, '#/');
  await page.locator('[data-add-heir="rachel-norman-reed"]').click();
  const dialog = page.getByRole('dialog', { name: 'Add a late heir' });
  await expect(dialog).toBeVisible();
  await page.evaluate(() => { location.hash = '#/check'; });
  await expect(dialog).toHaveCount(0);
  await page.goBack();
  await expect(page.locator('[data-add-heir="rachel-norman-reed"]')).toBeVisible();
  await expect(dialog).toHaveCount(0);
  await expect(page.locator('[data-person^="late-heir-"]')).toHaveCount(0);
});

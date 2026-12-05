import { expect, test } from '@playwright/test';
import copy from '../../../docs/refusals.json' with { type: 'json' };
import { landRows } from './edit-fixture';
import { expectAccessible, expectAccessibleFromTop, expectReady } from './privacy';

test.beforeEach(async ({ page }) => {
  await page.goto('./');
  await expectReady(page);
});

test('each_preset_refuses_with_the_catalog_wording', async ({ page }, testInfo) => {
  await page.getByRole('button', { name: 'Edit family' }).click();
  const sheet = page.getByRole('dialog', { name: 'Edit family' });
  await sheet.getByRole('tab', { name: 'Try to break it' }).click();
  for (const [label, code] of [
    ['Own grandfather', 'cycle'],
    ['Child born before parent', 'child_born_before_parent'],
    ['Same person twice', 'duplicate_person'],
    ["Remove widow's election", 'election_unknown'],
    ['Marry a parent', 'married_in_line'],
  ]) {
    await sheet.getByRole('button', { name: label, exact: true }).click();
    const toast = sheet.getByRole('alert').first();
    const { reason, fix } = copy.refusals.find((entry) => entry.code === code)!;
    await expect(toast.getByText(reason, { exact: true })).toBeVisible();
    await expect(toast.getByText(fix, { exact: true })).toBeVisible();
    await expect(sheet.getByRole('button', { name: label, exact: true })).toBeFocused();
    // The code sits under one closed Details, below the reason and fix.
    const codes = toast.locator('[data-refusal-codes]');
    await expect(codes).not.toHaveAttribute('open');
    await expect(codes.locator('code')).toBeHidden();
    await codes.getByText('Details', { exact: true }).click();
    await expect(codes.locator('code')).toHaveText(code);
    await expect(codes.locator('code')).toBeVisible();
  }
  await expect(sheet.getByRole('alert')).toHaveCount(3);
  await expectAccessible(page, testInfo);
});

test('a refusal card\'s Details opens from the keyboard inside the Edit sheet', async ({ page, browserName }) => {
  // WebKit's Tab skips buttons and summaries by default, so only the other engines walk it.
  test.skip(browserName === 'webkit', 'WebKit Tab skips buttons and summaries by default');
  await page.getByRole('button', { name: 'Edit family' }).click();
  const sheet = page.getByRole('dialog', { name: 'Edit family' });
  await sheet.getByRole('tab', { name: 'Try to break it' }).click();
  await sheet.getByRole('button', { name: 'Same person twice', exact: true }).click();
  const codes = sheet.getByRole('alert').first().locator('[data-refusal-codes]');
  const close = sheet.getByRole('button', { name: 'Close edit' });
  await expect(codes.locator('summary')).toBeVisible();
  // With no Fix button, the card's Details is the sheet's last control: the focus loop reaches it
  // backward from Close, and forward from it lands on Close.
  await close.focus();
  await page.keyboard.press('Shift+Tab');
  await expect(codes.locator('summary')).toBeFocused();
  await page.keyboard.press('Enter');
  await expect(codes).toHaveAttribute('open', '');
  await expect(codes.locator('code')).toHaveText('duplicate_person');
  await page.keyboard.press('Tab');
  await expect(close).toBeFocused();
});

test('a loop refusal prints the loop Relate found and frames its cards', async ({ page }, testInfo) => {
  await page.getByRole('button', { name: 'Edit family' }).click();
  const sheet = page.getByRole('dialog', { name: 'Edit family' });
  await sheet.getByRole('tab', { name: 'Try to break it' }).click();
  const framed = page.locator('.family button[data-loop]');
  await expect(framed).toHaveCount(0);

  await sheet.getByRole('button', { name: 'Own grandfather', exact: true }).click();
  let toast = sheet.getByRole('alert').first();
  await expect(toast.locator('[data-refusal-codes] code').first()).toHaveText('cycle');
  // One added line: J. C. Reed is J. J. Reed's child, and the new link would make J. J. Reed his.
  await expect(toast.locator('[data-refusal-loop]'))
    .toHaveText('Loop Relate found, new link dashed: (J. C. Reed)-[:CHILD_OF]->(J. J. Reed) new link -[:CHILD_OF]->(J. C. Reed)');
  await expect(toast.locator('.refusal-new-link')).toHaveText(' new link -[:CHILD_OF]->');
  await expect(framed.evaluateAll((cards) => cards.map((card) => card.getAttribute('data-person')).sort()))
    .resolves.toEqual(['jc-reed', 'jj-reed']);
  await expect(framed.first().getByText('Loop', { exact: true })).toBeVisible();
  // The frame is drawn inside the card, not with the outline, which stays the focus ring.
  expect(await framed.first().evaluate((card) => {
    const frame = getComputedStyle(card, '::before');
    return [getComputedStyle(card).outlineStyle, frame.content !== 'none', frame.borderTopStyle, frame.borderTopWidth];
  })).toEqual(['none', true, 'dashed', '3px']);

  await sheet.getByRole('button', { name: 'Marry a parent', exact: true }).click();
  toast = sheet.getByRole('alert').first();
  await expect(toast.locator('[data-refusal-codes] code').first()).toHaveText('married_in_line');
  await expect(toast.locator('[data-refusal-loop]'))
    .toHaveText('Loop Relate found, new link dashed: (J. C. Reed)-[:CHILD_OF]->(J. J. Reed) new link -[:MARRIED]-(J. C. Reed)');
  await expectAccessibleFromTop(page, testInfo);

  // A refusal with no loop adds no line.
  await sheet.getByRole('button', { name: 'Same person twice', exact: true }).click();
  await expect(sheet.getByRole('alert').first().locator('[data-refusal-codes] code').first()).toHaveText('duplicate_person');
  await expect(sheet.getByRole('alert').first().locator('[data-refusal-loop]')).toHaveCount(0);

  // With the sheet closed the frames stay on the cards until the refusals are dismissed.
  await sheet.getByRole('button', { name: 'Close edit' }).click();
  await expect(framed).toHaveCount(2);
  // Reached from the keyboard, a framed card shows its focus ring and its frame together. Only
  // Chromium counts this focus as :focus-visible; on every engine the frame leaves the outline free.
  const card = framed.first();
  if (testInfo.project.name.startsWith('chromium')) {
    await card.focus();
    await page.keyboard.press('Shift+Tab');
    await page.keyboard.press('Tab');
    await expect(card).toBeFocused();
    expect(await card.evaluate((element) => [element.matches(':focus-visible'), getComputedStyle(element).outlineStyle,
      getComputedStyle(element, '::before').borderTopStyle])).toEqual([true, 'solid', 'dashed']);
  }
  await expectAccessibleFromTop(page, testInfo);
  for (let left = 3; left > 0; left--) {
    await page.getByRole('alert').first().getByRole('button', { name: 'Dismiss' }).click();
    await expect(page.getByRole('alert')).toHaveCount(left - 1);
  }
  await expect(framed).toHaveCount(0);
});

test('last_good_result_stays', async ({ page }) => {
  const before = await landRows(page).innerText();
  await page.getByRole('button', { name: 'Edit family' }).click();
  const sheet = page.getByRole('dialog', { name: 'Edit family' });
  await sheet.getByRole('tab', { name: 'Change a date' }).click();
  await sheet.getByLabel('Person', { exact: true }).selectOption('rachel-norman-reed');
  await sheet.getByLabel('Date', { exact: true }).fill('1968-09-01');
  await sheet.getByRole('button', { name: 'Save and replay' }).click();
  const refusal = sheet.getByRole('alert');
  await expect(refusal).toContainText('rule_date_disputed');
  await expect(refusal).toContainText('Rachel Norman Reed');
  await sheet.getByRole('button', { name: 'Close edit' }).click();
  await expect.poll(() => landRows(page).innerText()).toBe(before);
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('8 owners. Smallest share 1/40.');
  await expect(landRows(page)).toHaveAttribute('data-holdings-asof', '1920-12-31');
});

test('stopped_band_shows_after_a_refused_edit', async ({ page }) => {
  const headline = page.getByRole('heading', { level: 1 });
  const before = (await headline.textContent())!;
  const band = page.getByText('Not updated. Shares unchanged.', { exact: true });
  await expect(band).toHaveCount(0);

  await page.getByRole('button', { name: 'Edit family' }).click();
  const sheet = page.getByRole('dialog', { name: 'Edit family' });
  await sheet.getByRole('tab', { name: 'Change a date' }).click();
  await sheet.getByLabel('Person', { exact: true }).selectOption('rachel-norman-reed');
  await sheet.getByLabel('Date', { exact: true }).fill('1968-09-01');
  await sheet.getByRole('button', { name: 'Save and replay' }).click();
  await expect(sheet.getByRole('alert')).toContainText('rule_date_disputed');
  await sheet.getByRole('button', { name: 'Close edit' }).click();

  await expect(band).toBeVisible();
  await expect(headline).toHaveText(before);
  await expect(page.locator('h1 + p').and(band)).toBeVisible();
  await page.evaluate(() => window.scrollTo(0, 0));
  const headlineBox = (await headline.boundingBox())!;
  const bandBox = (await band.boundingBox())!;
  const landBarBox = (await page.locator('.land-stage > .land-strip').boundingBox())!;
  // Within 1 px: layout rounds edges to subpixels, and a band over the headline is off by many.
  expect(bandBox.y).toBeGreaterThanOrEqual(headlineBox.y + headlineBox.height - 1);
  expect(bandBox.y).toBeLessThan(landBarBox.y);

  await page.getByRole('alert').getByRole('button', { name: 'Dismiss' }).click();
  await expect(band).toHaveCount(0);
});

test('focus_trap_and_return', async ({ page }) => {
  const opener = page.getByRole('button', { name: 'Edit family' });
  await opener.focus();
  await opener.press('Enter');
  const sheet = page.getByRole('dialog', { name: 'Edit family' });
  const close = sheet.getByRole('button', { name: 'Close edit' });
  const submit = sheet.getByRole('button', { name: 'Save and replay' });
  await expect(close).toBeFocused();
  await page.keyboard.press('Shift+Tab');
  await expect(submit).toBeFocused();
  await page.keyboard.press('Tab');
  await expect(close).toBeFocused();
  await page.keyboard.press('Escape');
  await expect(sheet).toHaveCount(0);
  await expect(opener).toBeFocused();
});

import { readFileSync } from 'node:fs';
import { expect, test } from '@playwright/test';
import { addChild, landRows } from './edit-fixture';
import { expectAccessible, expectReady } from './privacy';

test.beforeEach(async ({ page }) => {
  await page.goto('./');
  await expectReady(page);
});

test('adding_a_child_in_the_edit_sheet_asks_the_eligibility_question', async ({ page }) => {
  const catalogue = JSON.parse(readFileSync(new URL('../../../docs/refusals.json', import.meta.url), 'utf8')) as {
    refusals: { code: string; reason: string; fix: string }[];
  };
  const owners = landRows(page).locator('[data-owner]');
  const before = await owners.count();
  const child = 'Asked child';
  await page.getByRole('button', { name: 'Edit family' }).click();
  const sheet = page.getByRole('dialog', { name: 'Edit family' });
  await sheet.getByLabel('Name or role').fill(child);
  await sheet.getByLabel('Parent', { exact: true }).selectOption('rachel-norman-reed');
  await sheet.getByLabel('Birth date').fill('1890-01-01');
  await sheet.getByLabel('Last known alive').fill('1923-01-27');
  // The same question the new-family form asks, with no answer chosen.
  const question = sheet.getByRole('combobox', {
    name: `Is ${child} a birth child able to inherit from Rachel Norman Reed: not adopted out, not born outside the marriage without proof, not the parent's killer?`,
  });
  await expect(question).toHaveValue('');
  // The answer box is as wide as the sheet's other fields.
  const width = async (locator: typeof question) => (await locator.boundingBox())!.width;
  expect(Math.abs(await width(question) - await width(sheet.getByLabel('Parent', { exact: true })))).toBeLessThanOrEqual(1);
  // No answer leaves the link unconfirmed; a definite No has its own card.
  for (const [answer, code] of [['', 'inheritance_unconfirmed'], ['no', 'child_not_eligible']]) {
    const refusal = catalogue.refusals.find((row) => row.code === code)!;
    await question.selectOption(answer);
    await sheet.getByRole('button', { name: 'Save and replay' }).click();
    const stop = sheet.getByRole('alert').filter({ hasText: code });
    await expect(stop).toContainText(refusal.reason);
    await expect(stop).toContainText(refusal.fix);
    await expect(owners).toHaveCount(before);
    await expect(landRows(page).getByText(child)).toHaveCount(0);
  }
  await question.selectOption('yes');
  await sheet.getByRole('button', { name: 'Save and replay' }).click();
  await expect(landRows(page).getByText(child)).toBeVisible();
});

test('the late heir button asks the eligibility question first', async ({ page, browserName }, testInfo) => {
  const catalogue = JSON.parse(readFileSync(new URL('../../../docs/refusals.json', import.meta.url), 'utf8')) as {
    refusals: { code: string; reason: string; fix: string }[];
  };
  const owners = landRows(page).locator('[data-owner]');
  const before = await owners.count();
  const button = page.getByRole('button', { name: 'Add a late heir', exact: true });
  const question = 'Is Late heir (example) a birth child able to inherit from Rachel Norman Reed: not adopted out, '
    + "not born outside the marriage without proof, not the parent's killer?";
  // A titled dialog that reads its question as the description.
  const dialog = page.getByRole('dialog', { name: 'Add a late heir' });

  // Escape closes the question with nothing sent, and focus returns to the button.
  await button.click();
  await expect(dialog).toBeVisible();
  await expect(dialog.getByRole('heading', { name: 'Add a late heir' })).toBeVisible();
  await expect(dialog).toHaveAccessibleDescription(question);
  await expect(dialog.getByText(question, { exact: true })).toBeFocused();
  // Focused for screen readers, but not a control: no box over the sheet's header.
  await expect(dialog.getByText(question, { exact: true })).toHaveCSS('outline-style', 'none');
  await expect(dialog.getByRole('group').getByRole('button')).toHaveText(['Yes', 'No', 'Unknown']);
  await expectAccessible(page, testInfo);
  await page.keyboard.press('Escape');
  await expect(dialog).toHaveCount(0);
  await expect(button).toBeFocused();
  await expect(owners).toHaveCount(before);

  // A visible Cancel button does the same, for a phone with no Escape key.
  await button.click();
  await dialog.getByRole('button', { name: 'Cancel', exact: true }).click();
  await expect(dialog).toHaveCount(0);
  await expect(button).toBeFocused();
  await expect(owners).toHaveCount(before);

  // No and Unknown are refused with the catalogue's reason and fix; the land stays as it was.
  for (const [answer, code] of [['No', 'child_not_eligible'], ['Unknown', 'inheritance_unconfirmed']]) {
    const refusal = catalogue.refusals.find((row) => row.code === code)!;
    await button.click();
    await dialog.getByRole('button', { name: answer, exact: true }).click();
    const stop = page.getByRole('alert').filter({ hasText: code });
    await expect(stop).toContainText(refusal.reason);
    await expect(stop).toContainText(refusal.fix);
    await expect(owners).toHaveCount(before);
    await stop.getByRole('button', { name: 'Dismiss' }).click();
  }

  // Yes, chosen from the keyboard, adds the child.
  await button.click();
  // Safari moves Tab focus to buttons with Option+Tab unless the user changed that setting.
  await page.keyboard.press(browserName === 'webkit' ? 'Alt+Tab' : 'Tab');
  await expect(dialog.getByRole('button', { name: 'Yes', exact: true })).toBeFocused();
  await page.keyboard.press('Enter');
  await expect(page.getByRole('button', { name: 'Late heir added', exact: true })).toBeVisible();
  await expect(owners).toHaveCount(before + 1);
});

test('action_row_has_one_primary_and_no_lime_button', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.emulateMedia({ reducedMotion: 'reduce' });
  const replay = page.getByRole('button', { name: 'Replay from 1898', exact: true });
  const edit = page.getByRole('button', { name: 'Edit family', exact: true });
  const start = page.getByRole('button', { name: 'Start your own family', exact: true });
  const actions = page.locator('.edit-actions button');

  const colors = await page.evaluate(() => {
    const tokens = getComputedStyle(document.documentElement);
    const probe = document.createElement('span');
    document.body.append(probe);
    const color = (token: string) => {
      probe.style.backgroundColor = tokens.getPropertyValue(token).trim();
      return getComputedStyle(probe).backgroundColor;
    };
    const result = { green: color('--green'), lime: color('--lime') };
    probe.remove();
    return result;
  });

  await expect(actions).toHaveCount(4);
  await expect(replay).toHaveCSS('background-color', colors.green);
  for (const action of await actions.all()) {
    const background = await action.evaluate((button) => getComputedStyle(button).backgroundColor);
    expect(background).not.toBe(colors.lime);
    if (await action.textContent() !== 'Replay from 1898') expect(background).not.toBe(colors.green);
  }
  await expect(page.locator('button').filter({ hasText: '↗' })).toHaveCount(0);
  await expect(start.locator('[aria-hidden="true"]')).toHaveText('→');
  await expect(replay).toHaveText('Replay from 1898');
  await expect(edit).toHaveText('Edit family');

  const positions = () => actions.evaluateAll((buttons) => {
    const bar = document.querySelector('.land-stage')!;
    const timeline = document.querySelector('.date-slider')!;
    return buttons.map((button) => {
      const rect = button.getBoundingClientRect();
      return {
        beforeBar: Boolean(button.compareDocumentPosition(bar) & Node.DOCUMENT_POSITION_FOLLOWING),
        aboveBar: rect.bottom <= bar.getBoundingClientRect().top,
        afterTimeline: Boolean(timeline.compareDocumentPosition(button) & Node.DOCUMENT_POSITION_FOLLOWING),
        belowTimeline: rect.top >= Math.max(bar.getBoundingClientRect().bottom, timeline.getBoundingClientRect().bottom),
      };
    });
  });

  const above = { beforeBar: true, aboveBar: true, afterTimeline: false, belowTimeline: false };
  const below = { beforeBar: false, aboveBar: false, afterTimeline: true, belowTimeline: true };
  await expect.poll(positions).toEqual([above, above, above, above]);
  await page.setViewportSize({ width: 390, height: 844 });
  await expect.poll(positions).toEqual([above, below, below, below]);
});

test('add_child_shrinks_later_shares', async ({ page }, testInfo) => {
  await expect(landRows(page).locator('[data-owner="jc-reed"]')).toHaveAttribute('data-num', '5');
  await page.getByRole('button', { name: 'Add a late heir', exact: true }).click();
  await page.getByRole('dialog', { name: 'Add a late heir' }).getByRole('button', { name: 'Yes', exact: true }).click();
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('9 owners. Smallest share 1/50.');
  const change = page.getByRole('region', { name: 'Shares after replay' });
  await expect(change.getByText('8 owners got smaller')).toBeVisible();
  // The replay leaves out Elizabeth Norman Reed's 1902 death (she holds nothing), with no reason:
  // no empty stop card under the headline.
  await expect(page.locator('[data-stopped-death]')).toHaveCount(0);
  await expect(change.locator('.replay-outline').getByText('Before', { exact: true })).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath('before-after.png'), animations: 'disabled' });
  await change.getByText('Share changes', { exact: true }).click();
  await expect(change.getByRole('row', { name: /J. C. Reed.*5\/8.*3\/5/ })).toBeVisible();
  await expect(change.getByRole('row', { name: /Late heir.*1\/10/ })).toBeVisible();
  await expect(page.getByRole('region', { name: 'Family' }).getByRole('button', { name: /Late heir/ })).toBeVisible();
  // On a desktop, the late heir's piece of the bar never reads as the bare 1/10 its neighbour
  // shows. (A phone's bar folds both into one small-shares label.)
  if ((page.viewportSize()?.width ?? 0) >= 900) {
    const heirId = await page.getByRole('region', { name: 'Family' }).locator('button[data-new-heir="true"]').getAttribute('data-person');
    await expect(page.locator(`.land-label[data-label-owners='${JSON.stringify([heirId])}']`))
      .toHaveText(/^(Late heir \(example\) 1\/10|New 1\/10)$/);
  }
  await expectAccessible(page, testInfo);
});

test('the replay banner uses the new heir card name and owner share', async ({ page }) => {
  await page.getByRole('button', { name: 'Add a late heir', exact: true }).click();
  await page.getByRole('dialog', { name: 'Add a late heir' }).getByRole('button', { name: 'Yes', exact: true }).click();
  const heir = page.getByRole('region', { name: 'Family', exact: true }).locator('button[data-new-heir="true"]');
  await expect(heir).toBeVisible();
  const name = await heir.locator(':scope > span').innerText();
  const id = await heir.getAttribute('data-person');
  const share = await landRows(page).locator(`[data-owner="${id}"] strong`).innerText();
  const banner = page.getByRole('region', { name: 'Shares after replay' });
  await expect(banner.getByRole('heading')).toHaveText(`${name} gets ${share}`);
});

test('tree_stays_after_an_edit_on_desktop', async ({ page }) => {
  for (const viewport of [{ width: 1440, height: 900 }, { width: 1024, height: 768 }]) {
    await test.step(`${viewport.width}x${viewport.height}`, async () => {
      await page.setViewportSize(viewport);
      await page.goto('./');
      await expectReady(page);
      await page.getByRole('button', { name: 'Add a late heir', exact: true }).click();
      await page.getByRole('dialog', { name: 'Add a late heir' }).getByRole('button', { name: 'Yes', exact: true }).click();

      const family = page.getByRole('region', { name: 'Family', exact: true });
      const lateHeir = family.getByRole('button', { name: /Late heir \(example\)/ });
      await expect(lateHeir).toBeVisible();
      const chart = family.locator('.family-chart');
      await expect(chart).toBeVisible();
      await expect(family.locator('.family-list')).toHaveCount(0);

      await lateHeir.focus();
      await expect(lateHeir).toBeFocused();
      await expect(lateHeir).toBeInViewport({ ratio: 0.99 });
      const panelBox = (await family.boundingBox())!;
      const heirBox = (await lateHeir.boundingBox())!;
      // Within 1 px: layout rounds edges to subpixels, and a heir outside the panel is off by many.
      expect(heirBox.x).toBeGreaterThanOrEqual(panelBox.x - 1);
      expect(heirBox.x + heirBox.width).toBeLessThanOrEqual(panelBox.x + panelBox.width + 1);
      expect(heirBox.y).toBeGreaterThanOrEqual(panelBox.y - 1);
      expect(heirBox.y + heirBox.height).toBeLessThanOrEqual(panelBox.y + panelBox.height + 1);

      const heights = await chart.locator('button[data-person]').evaluateAll((buttons) =>
        buttons.map((button) => button.getBoundingClientRect().height));
      expect(Math.round(Math.min(...heights) * 100) / 100).toBeGreaterThanOrEqual(44);
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);

      await lateHeir.click();
      await expect(page.locator('[data-share-path]').getByRole('heading', { name: 'Late heir (example)', exact: true }))
        .toBeVisible();
    });
  }
});

test('undo_restores', async ({ page }) => {
  const before = await landRows(page).innerText();
  await page.getByRole('button', { name: 'Add a late heir', exact: true }).click();
  await page.getByRole('dialog', { name: 'Add a late heir' }).getByRole('button', { name: 'Yes', exact: true }).click();
  await expect(page.getByRole('heading', { level: 1 })).toContainText('9 owners');
  await page.getByRole('button', { name: 'Undo edit' }).click();
  await expect.poll(() => landRows(page).innerText()).toBe(before);
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('8 owners. Smallest share 1/40.');
  await expect(page.getByRole('region', { name: 'Shares after replay' })).toHaveCount(0);
});

test('same_name_people_stay_separate', async ({ page }) => {
  await addChild(page, 'Same name');
  await expect(page.getByRole('heading', { level: 1 })).toContainText('9 owners');
  await addChild(page, 'Same name');
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('10 owners. Smallest share 1/60.');
  const owners = landRows(page).getByRole('listitem').filter({ hasText: 'Same name' });
  await expect(owners).toHaveCount(2);
  const ids = await owners.evaluateAll((nodes) => nodes.map((node) => node.getAttribute('data-owner')));
  expect(new Set(ids).size).toBe(2);
});

test('changing_a_death_date_rebuilds_the_timeline', async ({ page }) => {
  await page.getByRole('button', { name: 'Edit family' }).click();
  const sheet = page.getByRole('dialog', { name: 'Edit family' });
  await sheet.getByRole('tab', { name: 'Change a date' }).click();
  await sheet.getByLabel('Person', { exact: true }).selectOption('rachel-norman-reed');
  await sheet.getByLabel('Date', { exact: true }).fill('1919-06-01');
  await sheet.getByRole('button', { name: 'Save and replay' }).click();
  await expect(landRows(page)).toHaveAttribute('data-holdings-asof', '1919-06-01');
  await expect(page.getByRole('slider', { name: 'Year' })).toHaveValue('1919');
});

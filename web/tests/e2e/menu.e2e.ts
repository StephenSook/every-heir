import { readFileSync } from 'node:fs';
import { expect, test } from '@playwright/test';
import { expectAccessible, expectReady } from './privacy';

// The court check's cases, each with its family export's title: the list the menu must show.
const court = JSON.parse(readFileSync(new URL('../../src/evidence/court.json', import.meta.url), 'utf8')) as {
  cases: { cite: string; verdict: string }[];
};
const exportsDir = new URL('../../../data/export/', import.meta.url);
const titles = new Map(['bell-v-carter', 'brittain-bros-v-davis', 'frady-v-irvin', 'gigger-v-white', 'hughes-v-heard',
  'jones-v-alexander', 'payton-v-johnson', 'reed-v-norman', 'roach-v-roach'].map((id) => {
  const { title } = JSON.parse(readFileSync(new URL(`${id}.json`, exportsDir), 'utf8')) as { title: string };
  return [title.replace(/ \([^()]*\)$/, ''), { id, title }] as const;
}));
const families = court.cases.map(({ cite, verdict }) => ({ ...titles.get(cite.replace(/, \d.*$/, ''))!, verdict }));

test('focus_trap_esc_return', async ({ page }, testInfo) => {
  await page.goto('./');
  await expectReady(page);
  const trigger = page.getByRole('button', { name: 'Menu', exact: true });
  await trigger.focus();
  await trigger.press('Enter');
  const menu = page.getByRole('dialog', { name: 'Menu' });
  const search = menu.getByRole('searchbox', { name: 'Find an action' });
  const close = menu.getByRole('button', { name: 'Close menu' });
  const last = menu.getByRole('button', { name: 'Under the hood' });
  await expect(search).toBeFocused();
  await page.keyboard.press('Shift+Tab');
  await expect(close).toBeFocused();
  await page.keyboard.press('Shift+Tab');
  await expect(last).toBeFocused();
  await page.keyboard.press('Tab');
  await expect(close).toBeFocused();
  await search.fill('court');
  await expect(menu.getByRole('button', { name: 'Court check' })).toBeVisible();
  await expect(last).toHaveCount(0);
  await search.press('ArrowDown');
  await expect(menu.getByRole('button', { name: 'Court check' })).toBeFocused();
  await expectAccessible(page, testInfo);
  await page.keyboard.press('Escape');
  await expect(menu).toBeHidden();
  await expect(trigger).toBeFocused();

  await trigger.press('Enter');
  await search.fill('court');
  await search.press('Escape');
  await expect(menu).toBeHidden();
  await expect(trigger).toBeFocused();

  await trigger.press('Enter');
  await menu.getByRole('button', { name: 'Court check' }).click();
  await expect(page.getByRole('heading', { name: 'Court check', level: 1 })).toBeFocused();
  await expect(menu).toBeHidden();
  await page.goBack();
  await expect(page.locator('[data-holdings-asof]')).toBeVisible();
});

test('replay_starts_at_the_first_year_and_can_finish', async ({ page }) => {
  await page.goto('./');
  await expectReady(page);
  const answer = page.locator('[data-holdings-asof]');
  await expect(answer).toHaveAttribute('data-holdings-asof', '1920-12-31');
  const replay = page.getByRole('button', { name: 'Replay from 1898' });
  // The replay starts before any recorded death: the first holder's whole share, never a date
  // inside J. J. Reed's 1898 to 1899 death range.
  const start = page.locator('.land-case').getByText('Before any recorded death', { exact: true });
  // With motion the start shows for about 160 ms before the first year, too short to catch by
  // polling on a busy runner, so a watcher set before the press records that it showed.
  await page.evaluate(() => {
    const seen = { start: false };
    (window as unknown as { replaySeen: typeof seen }).replaySeen = seen;
    const look = () => {
      seen.start ||= [...document.querySelectorAll('.land-case *')].some((element) => element.textContent === 'Before any recorded death');
    };
    new MutationObserver(look).observe(document.body, { subtree: true, childList: true, characterData: true });
  });
  await replay.click();
  await expect(page.getByRole('button', { name: 'Pause replay' })).toBeVisible();
  await expect(replay).toBeVisible({ timeout: 8000 });
  expect(await page.evaluate(() => (window as unknown as { replaySeen: { start: boolean } }).replaySeen.start)).toBe(true);
  await expect(answer).toHaveAttribute('data-holdings-asof', '1920-12-31');

  await page.emulateMedia({ reducedMotion: 'reduce' });
  await replay.click();
  await expect(start).toBeVisible();
  await expect(page.getByRole('slider', { name: 'Year' })).toHaveValue('1898');
  await expect(page.getByRole('list', { name: 'Original owners of the tract' }).getByRole('listitem')).toHaveCount(1);
  await expect(page.getByText('Shares are not known on this date.')).toHaveCount(0);
  await expect(replay).toBeVisible();
  await expect(page.locator('.land-motion[data-phase]')).toHaveCount(0);
});

test('the family form menu opens and goes to Court check', async ({ page }) => {
  await page.goto('./');
  await expectReady(page);
  await page.getByRole('button', { name: 'Start your own family', exact: true }).click();
  const trigger = page.getByRole('banner').getByRole('button', { name: 'Menu', exact: true });
  const menu = page.getByRole('dialog', { name: 'Menu' });
  await expect(trigger).toBeVisible();
  await trigger.click();
  await expect(menu.getByRole('searchbox')).toBeFocused();
  await page.keyboard.press('Escape');
  await expect(trigger).toBeFocused();
  await page.keyboard.press('/');
  await expect(menu.getByRole('searchbox')).toBeFocused();
  await menu.getByRole('button', { name: 'Court check', exact: true }).click();
  await expect(page).toHaveURL(/#\/check$/);
  await expect(page.getByRole('heading', { name: 'Court check', level: 1 })).toBeFocused();
  await expect(trigger).toHaveCount(1);
});

test('the_menu_lists_the_nine_court_families_and_opens_one', async ({ page }, testInfo) => {
  expect(families).toHaveLength(9);
  await page.goto('./');
  await expectReady(page);
  await page.getByRole('button', { name: 'Menu', exact: true }).click();
  const menu = page.getByRole('dialog', { name: 'Menu' });
  const list = menu.locator('section').filter({ has: page.getByRole('heading', { name: 'Families' }) });
  const buttons = list.getByRole('button');
  await expect(buttons).toHaveCount(9);
  // Each button: the family title, and under it the verdict word (and "on screen" for this family).
  const rows = () => buttons.evaluateAll((items) => items.map((item) => {
    const text = (item.querySelector('.menu-label') ?? item.querySelector(':scope > span'))!;
    return [text.firstChild?.textContent, text.querySelector('.menu-detail')?.textContent, item.getAttribute('aria-current')];
  }));
  expect(await rows()).toEqual(families.map(({ title, verdict, id }) => id === 'reed-v-norman'
    ? [title, `${verdict} · on screen`, 'true'] : [title, verdict, null]));
  await expectAccessible(page, testInfo);

  // The verdict word filters too.
  await menu.getByRole('searchbox', { name: 'Find an action' }).fill('refused');
  const refused = families.filter(({ verdict }) => verdict === 'refused');
  expect(refused.length).toBeGreaterThan(0);
  await expect(buttons).toHaveCount(refused.length);
  expect((await rows()).map(([title]) => title)).toEqual(refused.map(({ title }) => title));
  const bell = families.find(({ id }) => id === 'bell-v-carter')!;
  await buttons.filter({ hasText: bell.title }).click();
  await expect(menu).toBeHidden();
  await expect(page).toHaveURL(/#\/\?family=bell-v-carter$/);
  await expect(page.locator('#land').getByText(bell.title, { exact: true })).toBeVisible();
  await expectReady(page);
  await page.getByRole('button', { name: 'Menu', exact: true }).click();
  await expect(buttons).toHaveCount(9);
  expect((await rows()).filter(([, , current]) => current).map(([title]) => title)).toEqual([bell.title]);
});

test('the case label opens the same court families as the menu', async ({ page }, testInfo) => {
  const reed = families.find(({ id }) => id === 'reed-v-norman')!;
  const bell = families.find(({ id }) => id === 'bell-v-carter')!;
  await page.goto('./');
  await expectReady(page);
  const trigger = page.getByRole('button', { name: reed.title, exact: true });
  const menuTrigger = page.getByRole('button', { name: 'Menu', exact: true });
  const menu = page.getByRole('dialog', { name: 'Menu' });
  const list = page.getByRole('list', { name: 'Court families' });
  const choices = list.getByRole('button');
  await expect(trigger).toHaveAttribute('aria-expanded', 'false');
  await expect(list).toBeHidden();

  await menuTrigger.click();
  const menuChoices = menu.locator('section').filter({ has: page.getByRole('heading', { name: 'Families' }) }).getByRole('button');
  await expect(menuChoices).toHaveCount(9);
  const menuRows = await menuChoices.evaluateAll((items) => items.map((item) => {
    const text = (item.querySelector('.menu-label') ?? item.querySelector(':scope > span'))!;
    return [text.firstChild?.textContent?.trim(), text.querySelector('small')?.textContent, item.getAttribute('aria-current')];
  }));
  await page.keyboard.press('Escape');

  await trigger.focus();
  await page.keyboard.press('Enter');
  await expect(trigger).toHaveAttribute('aria-expanded', 'true');
  await expect(choices).toHaveCount(9);
  expect(await choices.evaluateAll((items) => items.map((item) => [
    item.firstChild?.textContent?.trim(), item.querySelector('small')?.textContent, item.getAttribute('aria-current'),
  ]))).toEqual(menuRows);
  await expect(list.locator('[aria-current="true"]')).toContainText('on screen');

  const viewport = page.viewportSize()!;
  const minimum = viewport.width <= 899 ? 44 : 24;
  for (const button of [trigger, ...await choices.all()]) {
    const bounds = (await button.boundingBox())!;
    expect(bounds.height).toBeGreaterThanOrEqual(minimum);
    expect(bounds.width).toBeGreaterThanOrEqual(minimum);
    expect(bounds.x).toBeGreaterThanOrEqual(0);
    expect(bounds.x + bounds.width).toBeLessThanOrEqual(viewport.width);
  }
  // On a phone the open list sits in the page, above the headline and Replay, never over them.
  if (viewport.width <= 899) {
    const listBox = (await list.boundingBox())!;
    for (const control of [page.getByRole('heading', { level: 1 }), page.getByRole('button', { name: /^Replay from/ })]) {
      const box = (await control.boundingBox())!;
      expect(box.y, 'nothing under the open list').toBeGreaterThanOrEqual(listBox.y + listBox.height);
    }
  }
  await page.keyboard.press('ArrowDown');
  await expect(choices.first()).toBeFocused();
  await page.keyboard.press('ArrowDown');
  await expect(choices.nth(1)).toBeFocused();
  await expectAccessible(page, testInfo);
  await page.keyboard.press('Escape');
  await expect(list).toBeHidden();
  await expect(trigger).toHaveAttribute('aria-expanded', 'false');
  await expect(trigger).toBeFocused();

  await page.keyboard.press('Space');
  await expect(list).toBeVisible();
  await menuTrigger.click();
  await expect(list).toBeHidden();
  await expect(menu).toBeVisible();
  await page.keyboard.press('Escape');

  await trigger.click();
  await choices.filter({ hasText: bell.title }).click();
  await expect(list).toBeHidden();
  await expect(page).toHaveURL(/#\/\?family=bell-v-carter$/);
  await expectReady(page);
  const bellTrigger = page.getByRole('button', { name: bell.title, exact: true });
  await expect(bellTrigger).toBeVisible();
  await bellTrigger.click();
  await expect(list.locator('[aria-current="true"]')).toContainText(bell.title);
});

// Each family's status sits under its name, left-aligned with it, and every action that leaves for
// another view, Edit family included, shows the arrow.
test('the menu sets each status under its name, and Edit family has its arrow', async ({ page }) => {
  await page.goto('./');
  await expectReady(page);
  await page.getByRole('banner').getByRole('button', { name: 'Menu', exact: true }).click();
  const menu = page.getByRole('dialog', { name: 'Menu' });
  const rows = menu.locator('[data-menu-action]').filter({ has: page.locator('.menu-detail') });
  expect(await rows.count()).toBeGreaterThanOrEqual(9);
  for (const row of await rows.all()) {
    const [name, detail] = await Promise.all([row.locator('.menu-label').boundingBox(), row.locator('.menu-detail').boundingBox()]);
    expect(Math.abs(detail!.x - name!.x)).toBeLessThanOrEqual(1);
  }
  await expect(menu.getByRole('button', { name: 'Edit family' }).locator('.action-arrow')).toHaveCount(1);
});

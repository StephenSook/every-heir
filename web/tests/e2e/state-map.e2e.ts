import { readFileSync } from 'node:fs';
import { expect, test, type Page, type Route } from '@playwright/test';
import { expectAccessibleFromTop, expectReady } from './privacy';
import { expectPhoneWidth, fillStateForm } from './state-form-fixture';

const listed = ['Georgia', 'Alabama', 'Florida', 'New York', 'North Carolina', 'South Carolina', 'Texas', 'Virginia'];

async function openWorkedExample(page: Page) {
  await page.goto('./#/?example=ga-fl-shared-child');
  await expectReady(page);
  await expect(page.locator('.state-land .state-tract')).toHaveCount(2);
}

test('the worked example maps the eight covered states, Georgia as the court-checked one', async ({ page }, testInfo) => {
  const failures: string[] = [];
  page.on('pageerror', (error) => failures.push(error.message));
  page.on('console', (message) => { if (message.type() === 'error') failures.push(message.text()); });
  await openWorkedExample(page);
  const section = page.locator('[data-state-map]');
  await expect(section.getByRole('heading', { level: 2 })).toHaveText('States covered');
  const map = section.locator('svg');
  await expect(map).toBeVisible();
  // The map is for pointing: hidden from screen readers, out of the tab order. The list is the
  // same links for everyone.
  await expect(map).toHaveAttribute('aria-hidden', 'true');
  const covered = map.locator('a[data-state]');
  await expect(covered).toHaveCount(8);
  expect((await covered.evaluateAll((links) => links.map((link) => link.getAttribute('data-state')))).sort())
    .toEqual(['AL', 'FL', 'GA', 'NC', 'NY', 'SC', 'TX', 'VA']);
  for (const link of await covered.all()) {
    await expect(link).toHaveAttribute('tabindex', '-1');
    expect(await link.evaluate((element) => (element as SVGAElement).tabIndex)).toBe(-1);
  }
  await expect(map.locator('a.court')).toHaveCount(1);
  await expect(map.locator('a.court')).toHaveAttribute('data-state', 'GA');
  await expect(map.locator(':scope > path')).toHaveCount(43);
  // Georgia in lime with an ink edge, the other covered states in forest, the rest in the quiet fill.
  const fill = (selector: string) => map.locator(selector).first().evaluate((path) => {
    const style = getComputedStyle(path);
    return [style.fill, style.stroke];
  });
  expect(await fill('a.court path')).toEqual(['rgb(104, 241, 43)', 'rgb(15, 21, 19)']);
  expect((await fill('a[data-state="FL"] path'))[0]).toBe('rgb(35, 108, 60)');
  expect((await fill(':scope > path'))[0]).toBe('rgb(231, 233, 219)');

  await expect(section.getByRole('heading', { level: 3 })).toHaveText([
    'Full court check', 'Statute-checked (New York also has a smaller court check)',
  ]);
  const links = section.getByRole('link');
  await expect(links).toHaveText(listed);
  for (const [index, name] of listed.entries()) {
    await expect(links.nth(index)).toHaveAccessibleName(`Start a family in ${name}`);
  }
  await expect(links.first()).toHaveAttribute('href', '#/?start=own&state=GA');
  await expectPhoneWidth(page);
  // Before the axe run: axe's injected stylesheet is a CSP error in WebKit's console.
  expect(failures).toEqual([]);
  await expectAccessibleFromTop(page, testInfo);
});

test('a covered state on the map starts that state\'s family form', async ({ page }) => {
  await openWorkedExample(page);
  await page.locator('[data-state-map] svg a[data-state="TX"]').click();
  await expect(page.getByRole('heading', { name: 'Start your own family', exact: true })).toBeFocused();
  await expect(page).toHaveURL(/#\/$/);
  const form = page.locator('.own-family form');
  await expect(form.getByRole('combobox', { name: 'State', exact: true })).toHaveValue('TX');
  await expect(page.locator('.state-land')).toHaveCount(0);
});

test('from the keyboard, a state in the list starts its form, and Florida asks its homestead question', async ({ page }) => {
  await openWorkedExample(page);
  await page.locator('[data-state-map]').getByRole('link', { name: 'Start a family in Florida' }).focus();
  await page.keyboard.press('Enter');
  await expect(page.getByRole('heading', { name: 'Start your own family', exact: true })).toBeFocused();
  const form = page.locator('.own-family form');
  await expect(form.getByRole('combobox', { name: 'State', exact: true })).toHaveValue('FL');
  await expect(form.getByLabel(/homestead at death/)).toHaveCount(1);
  // Away and into the form again with no state: it starts in Georgia, as before.
  await page.goto('./#/judge');
  await page.getByRole('main').getByRole('link', { name: 'Start your own family' }).click();
  await expect(page.getByRole('heading', { name: 'Start your own family', exact: true })).toBeFocused();
  await expect(form.getByRole('combobox', { name: 'State', exact: true })).toHaveValue('GA');
});

test.describe('when the map cannot load', () => {
  // A service worker's fetch is not seen by page.route.
  test.use({ serviceWorkers: 'block' });
  const shapes = JSON.parse(readFileSync(new URL('../../public/us-states.json', import.meta.url), 'utf8'));
  // The committed shapes with Florida's drawn as a single point, which has nothing to press.
  const pointFlorida = JSON.stringify({ ...shapes, states: { ...shapes.states, FL: { name: 'Florida', d: 'M0 0' } } });
  const json = (body: string) => (route: Route) => route.fulfill({ status: 200, contentType: 'application/json', body });
  for (const [label, url, handle] of [
    ['the map script fails to load', '**/assets/StateMap-*.js', (route: Route) => route.abort()],
    ['the shapes request fails', '**/us-states.json', (route: Route) => route.abort()],
    ['the file is not the shapes file', '**/us-states.json', json('{"viewBox":"0 0 1 1","states":{}}')],
    ['a covered state\'s shape draws nothing', '**/us-states.json', json(pointFlorida)],
  ] as const) {
    test(`the worked example still opens with its list of states when ${label}`, async ({ page }) => {
      let asked = 0;
      await page.route(url, (route) => { asked += 1; return handle(route); });
      await openWorkedExample(page);
      const section = page.locator('[data-state-map]');
      await expect(section.getByRole('link')).toHaveText(listed);
      await expect.poll(() => asked).toBeGreaterThan(0);
      await expect(section.locator('svg')).toHaveCount(0);
      await section.getByRole('link', { name: 'Start a family in New York' }).click();
      await expect(page.locator('.own-family form').getByRole('combobox', { name: 'State', exact: true })).toHaveValue('NY');
    });
  }
});

test('a typed family\'s state land shows no map and asks for no shapes', async ({ context, page }) => {
  const asked: string[] = [];
  context.on('request', (request) => { if (request.url().includes('us-states')) asked.push(request.url()); });
  const { form } = await fillStateForm(page, 'FL');
  await form.getByRole('button', { name: 'Work out shares' }).click();
  await expect(page.locator('.state-land .state-tract')).toHaveCount(2);
  await expect(page.locator('[data-state-map]')).toHaveCount(0);
  expect(asked).toEqual([]);
});

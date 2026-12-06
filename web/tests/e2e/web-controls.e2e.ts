import { expect, test } from '@playwright/test';
import { fillOwnFamily } from './own-family-fixture';
import { expectAccessible, expectReady } from './privacy';
import { sizedFacts } from '../fixtures/sized-family';

test('family form buttons use the same type size as Replay', async ({ page }) => {
  await page.goto('./');
  await expectReady(page);
  const fontSize = await page.getByRole('button', { name: 'Replay from 1898' })
    .evaluate((button) => getComputedStyle(button).fontSize);
  await page.getByRole('button', { name: 'Start your own family', exact: true }).click();
  const primary = page.getByRole('button', { name: 'Work out shares', exact: true });
  const back = page.getByRole('button', { name: 'Back to court family', exact: true });
  expect(parseFloat(fontSize)).toBeGreaterThanOrEqual(16);
  await expect(primary).toHaveCSS('font-size', fontSize);
  await expect(back).toHaveCSS('font-size', fontSize);
});

test('the engine button name includes its visible verification text', async ({ page }) => {
  await page.goto('./');
  await expectReady(page);
  const cell = page.locator('#engine-status');
  const status = await cell.getByRole('status').innerText();
  const button = cell.getByRole('button').filter({ hasText: status });
  const store = await button.getByText(/^Store /).textContent();
  // The name says where the button goes, after its visible text.
  await expect(button).toHaveAccessibleName(`${status} ${store}, open Under the hood in For judges`);
});

// The header's verification cell opens a page, so it shows an arrow, as the menu's links do, and
// underlines its line under the pointer or keyboard focus.
test('the engine button shows it opens a page', async ({ page }) => {
  await page.goto('./');
  await expectReady(page);
  const cell = page.locator('#engine-status');
  const button = cell.getByRole('button', { name: /^Relate .*Verified in this tab/ });
  const status = cell.getByRole('status');
  const arrow = button.locator('.engine-arrow');
  await expect(arrow).toBeVisible();
  await expect(arrow).toHaveText('\u00a0→');
  await expect(arrow).toHaveAttribute('aria-hidden', 'true');
  // The arrow ends the status text's last line (a phone wraps the status onto two).
  const arrowBox = (await arrow.boundingBox())!;
  const lastLine = await status.evaluate((element) => {
    const { right, bottom } = [...element.getClientRects()].at(-1)!;
    return { right, bottom };
  });
  expect(Math.abs(arrowBox.y + arrowBox.height - lastLine.bottom)).toBeLessThan(2);
  expect(arrowBox.x).toBeGreaterThanOrEqual(lastLine.right - 1);
  await expect(status).toHaveCSS('text-decoration-line', 'none');
  await button.focus();
  await expect(status).toHaveCSS('text-decoration-line', 'underline');
  await button.blur();
  await expect(status).toHaveCSS('text-decoration-line', 'none');
  await button.hover();
  await expect(status).toHaveCSS('text-decoration-line', 'underline');
});

test('keyboard opens and closes the menu and its state is announced', async ({ page }, testInfo) => {
  await page.goto('./');
  await expectReady(page);
  const menu = page.getByRole('button', { name: 'Menu', exact: true, includeHidden: true });
  await expect(menu).toHaveAttribute('aria-expanded', 'false');
  await menu.focus();
  await page.keyboard.press('/');
  const dialog = page.getByRole('dialog', { name: 'Menu' });
  await expect(dialog.getByRole('searchbox')).toBeFocused();
  await expect(menu).toHaveAttribute('aria-expanded', 'true');
  await expectAccessible(page, testInfo);
  await page.keyboard.press('Escape');
  await expect(menu).toBeFocused();
  await expect(menu).toHaveAttribute('aria-expanded', 'false');

  await menu.press('Space');
  await dialog.getByRole('button', { name: 'For judges' }).click();
  const install = page.getByText('Install for offline use', { exact: true });
  await install.click();
  await expect(page.getByText(/iPhone.*Share.*Add to Home Screen/)).toBeVisible();
  await expect(page.getByText(/Android.*Chrome.*Install/)).toBeVisible();

  await page.locator('#engine-status').getByRole('button', { name: /^Relate .*Verified in this tab/ }).click();
  await expect(page.getByRole('region', { name: 'Under the hood' }).locator('details').first()).toHaveAttribute('open', '');
});

test('signature status names the facts a family still needs', async ({ page }) => {
  await page.goto('./');
  await expectReady(page);
  const { eligibility } = await fillOwnFamily(page);
  for (const date of await page.getByLabel('Evidence date').all()) await date.fill('2010-05-02');
  await eligibility.selectOption('yes');
  await page.getByRole('button', { name: 'Work out shares' }).click();
  await expect(page.getByRole('heading', { level: 1 })).toContainText('2 owners');
  const slider = page.getByRole('slider', { name: 'Year' });
  await slider.press('End');
  await expect(slider).toHaveValue('2011');
  await page.locator('.signature-opener, .signatures > summary', { hasText: /^Whose signature \(\d+\)$/ }).click();
  const signatures = page.getByRole('table', { name: /Owners on.*2011/ });
  await expect(signatures.getByRole('row', { name: /Child/ })).toContainText('Confirm whether the owner is living.');
});

test('a family over 300 people opens one generation at a time', async ({ page }, testInfo) => {
  // Test fixture: give the real renderer 298 more connected relatives. The
  // three people entered through the form and their two shares still run in WASM.
  await page.addInitScript((extra) => {
    const BrowserWorker = window.Worker;
    window.Worker = class extends BrowserWorker {
      constructor(...args: ConstructorParameters<typeof Worker>) {
        super(...args);
        this.addEventListener('message', (event) => {
          if (!event.isTrusted || event.data?.kind !== 'own_view') return;
          event.stopImmediatePropagation();
          const { facts } = event.data;
          this.dispatchEvent(new MessageEvent('message', { data: {
            ...event.data,
            facts: { ...facts, people: [...facts.people, ...extra.people],
              child_of: [...facts.child_of, ...extra.child_of] },
          } }));
        });
      }
    };
  }, sizedFacts(298));
  await page.goto('./');
  await expectReady(page);
  const { eligibility } = await fillOwnFamily(page);
  await eligibility.selectOption('yes');
  await page.getByRole('button', { name: 'Work out shares' }).click();
  await expect(page.getByRole('heading', { level: 1 })).toContainText('2 owners');
  const family = page.getByRole('region', { name: 'Family', exact: true });
  const people = family.locator('[data-person]');
  await expect(people).toHaveCount(0);
  await family.getByText(/^Generation 1,/).click();
  await expect(people).toHaveCount(3);
  await expect(family.getByRole('button', { name: 'First holder' })).toBeVisible();
  await expect(family.locator('[data-person="p1"]')).toHaveCount(0);
  await expectAccessible(page, testInfo);
  await family.getByText(/^Generation 1,/).click();
  await expect(people).toHaveCount(0);
});

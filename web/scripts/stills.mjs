import { execFileSync } from 'node:child_process';
import { mkdir, readFile, readdir, writeFile } from 'node:fs/promises';
import { join } from 'node:path';
import { parseArgs } from 'node:util';
import { chromium, expect, webkit } from '@playwright/test';

const viewports = [{ width: 1440, height: 900 }, { width: 390, height: 844 }];
const ready = (page) => page.locator('#engine-status [role="status"]');
const headline = (page) => page.getByRole('heading', { level: 1 });
const path = (page) => page.getByRole('dialog', { name: 'J. C. Reed', exact: true });
const edit = (page) => page.getByRole('dialog', { name: 'Edit family', exact: true });

function protectionCookie(origin) {
  // Vercel CLI mints the credential. Keep the cookie in memory and bind it to
  // the exact HTTPS origin. Never print the jar or save browser storage state.
  const jar = execFileSync('vercel', [
    'curl', origin.href, '--', '--fail', '--silent', '--show-error', '--max-time', '25',
    '--header', 'x-vercel-set-bypass-cookie: true', '--cookie-jar', '-', '--output', '/dev/null',
  ], { encoding: 'utf8', timeout: 35_000, stdio: ['ignore', 'pipe', 'ignore'] });
  for (const line of jar.split('\n')) {
    const [domain, subdomains, path, secure, expires, name, value] = line.split('\t');
    if (domain === `#HttpOnly_${origin.hostname}` && subdomains === 'FALSE' &&
        path === '/' && secure === 'TRUE' && name === '_vercel_jwt' && value) {
      const expiry = Number(expires);
      if (!Number.isFinite(expiry) || (expiry > 0 && expiry <= Date.now() / 1000)) break;
      return { name, value, url: origin.href, secure: true, httpOnly: true };
    }
  }
  throw new Error('Blocked by protection: Vercel CLI returned no usable browser session.');
}

// A public deployment answers 200 itself and needs no cookie. A protected one answers with a
// redirect to Vercel's sign-in on another origin, a 401 or a 403, and then the CLI mints the
// cookie. A redirect within the same origin is the site's own, so it needs no cookie either.
async function needsProtectionCookie(origin) {
  const response = await fetch(origin.href, { redirect: 'manual', signal: AbortSignal.timeout(25_000) });
  if (response.status === 200) return false;
  if (response.status >= 300 && response.status < 400) {
    return new URL(response.headers.get('location') ?? '', origin).origin !== origin.origin;
  }
  if (response.status === 401 || response.status === 403) return true;
  throw new Error(`Production request failed (HTTP ${response.status}).`);
}

async function readyOn(page, origin) {
  const response = await page.goto(origin.href);
  if (!response?.ok() || new URL(page.url()).origin !== origin.origin) {
    throw new Error('Blocked by protection or production request failed.');
  }
  await expect(ready(page)).toContainText('Verified in this tab');
  return page.locator('meta[name="every-heir-build"]').getAttribute('content');
}

async function capture(context, origin, out, viewport) {
  const page = await context.newPage();
  const name = `${viewport.width}x${viewport.height}`;
  const files = [];
  const sha = await readyOn(page, origin);
  if (!/^[a-f0-9]{40}$/.test(sha ?? '')) throw new Error('The page has no valid build SHA.');

  async function still(label, fullPage = false) {
    if (new URL(page.url()).origin !== origin.origin) throw new Error('The page left the deployment.');
    if (await page.locator('meta[name="every-heir-build"]').getAttribute('content') !== sha) {
      throw new Error('The deployment changed during capture.');
    }
    const filename = `${label}-${name}.png`;
    await page.screenshot({ path: join(out, filename), animations: 'disabled', fullPage });
    files.push(filename);
  }

  await expect(headline(page)).toContainText('8 owners');
  await still('01-land-verified');
  const slider = page.getByRole('slider', { name: 'Year' });
  await slider.press('Home');
  await expect(page.locator('[data-holdings-asof="1898-12-31"]')).toBeVisible();
  await expect(headline(page)).toContainText('1 owner');
  await still('02-land-1898');

  await slider.press('PageUp');
  await expect(slider).toHaveValue('1899');
  await slider.press('PageUp');
  await expect(page.locator('[data-holdings-asof="1920-12-31"]')).toBeVisible();
  await expect(page.locator('.land-motion[data-phase]')).toHaveCount(0);
  await page.locator('.land-owners [data-owner="jc-reed"] button').click();
  await expect(path(page).locator('[data-line-product]')).toHaveCount(2);
  if (viewport.width >= 900) await page.evaluate(() => globalThis.scrollTo(0, 0));
  await still('03-land-1920-selected');
  await path(page).getByRole('button', { name: 'Show the write' }).first().click();
  await expect(path(page).getByText('write_shares.cypher', { exact: true }).first()).toBeVisible();
  await still('04-path-rules');
  await page.getByRole('button', { name: 'Close path' }).click();

  await page.getByRole('button', { name: 'Edit family' }).click();
  await expect(edit(page).getByLabel('Name or role')).toBeVisible();
  await still('05-edit-add-person');
  await edit(page).getByRole('button', { name: 'Close edit' }).click();
  await page.getByRole('button', { name: 'Add a late heir' }).click();
  await page.getByRole('dialog', { name: 'Add a late heir' })
    .getByRole('button', { name: 'Yes', exact: true }).click();
  const changes = page.getByRole('region', { name: 'Shares after replay' });
  await expect(changes.getByRole('heading')).toContainText('Example heir');
  await changes.getByText('Share changes', { exact: true }).click();
  await expect(changes.getByRole('table')).toBeVisible();
  await still('06-late-heir-deltas');
  await page.getByRole('button', { name: 'Undo edit' }).click();
  await expect(headline(page)).toContainText('8 owners');

  await page.getByRole('button', { name: 'Edit family' }).click();
  await edit(page).getByRole('tab', { name: 'Try to break it' }).click();
  await edit(page).getByRole('button', { name: 'Own grandfather' }).click();
  await expect(edit(page).getByRole('alert')).toContainText('cycle');
  await still('07-refused-edit');
  await edit(page).getByRole('button', { name: 'Dismiss', exact: true }).click();
  await edit(page).getByRole('button', { name: 'Close edit' }).click();

  await page.getByText('Whose signature', { exact: true }).click();
  await expect(page.getByRole('table', { name: /Owners on/ })).toBeVisible();
  await expect(page.getByText('Owners under the facts entered here. A lawyer confirms who must sign.')).toBeVisible();
  await still('08-signatures');
  if (viewport.width < 900) await page.getByRole('button', { name: 'Close signatures' }).click();

  await page.evaluate(() => { globalThis.location.hash = '#/worksheet'; });
  await expect(page.getByRole('table', { name: 'Owner shares' })).toBeVisible();
  await page.emulateMedia({ media: 'print' });
  await expect(page.getByRole('banner')).toBeHidden();
  await still('09-worksheet-print');
  await page.emulateMedia({ media: 'screen' });

  await page.evaluate(() => { globalThis.location.hash = '#/check'; });
  await expect(page.getByRole('heading', { name: 'Sealed court check' })).toBeVisible();
  await expect(page.getByRole('table', { name: 'Model test' })).toBeVisible();
  await still('10-court-and-model-check', true);

  await page.evaluate(() => { globalThis.location.hash = '#/judge'; });
  await expect(page.getByRole('link', { name: 'Open the 1919 land' })).toBeVisible();
  await still('11-judge');
  await page.getByRole('button', { name: 'Menu', exact: true }).click();
  await expect(page.getByRole('dialog', { name: 'Menu' })).toBeVisible();
  await still('12-command-menu');
  await page.getByRole('button', { name: 'Close menu' }).click();
  const hood = page.getByRole('region', { name: 'Under the hood' });
  await hood.getByText('Under the hood', { exact: true }).click();
  await hood.locator('[data-hood-row] summary').first().click();
  const primitive = hood.getByText('@relate/relate-wasm', { exact: true });
  await expect(primitive).toBeVisible();
  await primitive.scrollIntoViewIfNeeded();
  await still('13-under-the-hood');

  await page.evaluate(() => { globalThis.location.hash = '#/'; });
  await expect(headline(page)).toContainText('8 owners');
  await expect.poll(() => page.evaluate(() => Boolean(globalThis.navigator.serviceWorker.controller))).toBe(true);
  await context.setOffline(true);
  const cached = await page.reload();
  if (!cached?.ok() || !cached.fromServiceWorker()) throw new Error('Offline reload missed the service worker.');
  await expect(ready(page)).toContainText('Offline');
  await expect(headline(page)).toContainText('8 owners');
  await still('14-land-offline');

  if (files.length !== 14 || new Set(files).size !== 14) throw new Error('Expected 14 distinct stills per viewport.');
  return { sha, files };
}

async function main() {
  const { values } = parseArgs({ options: { origin: { type: 'string' }, out: { type: 'string' } } });
  if (!values.origin || !values.out) throw new Error('Usage: node stills.mjs --origin <https-origin> --out <new-directory>');
  const origin = new URL(values.origin);
  if (origin.protocol !== 'https:' || origin.href !== `${origin.origin}/` || origin.username || origin.password) {
    throw new Error('Use the HTTPS deployment origin without credentials or a path.');
  }
  const cookie = await needsProtectionCookie(origin) ? protectionCookie(origin) : undefined;
  await mkdir(values.out);
  let buildSha;
  for (const [name, launcher] of Object.entries({ chromium, webkit })) {
    const out = join(values.out, name);
    await mkdir(out);
    const browser = await launcher.launch();
    try {
      for (const viewport of viewports) {
        const context = await browser.newContext({ viewport });
        try {
          if (cookie) await context.addCookies([cookie]);
          const { sha } = await capture(context, origin, out, viewport);
          buildSha ??= sha;
          if (buildSha !== sha) throw new Error('The deployment changed between viewports.');
        } finally {
          await context.close();
        }
      }
    } finally {
      await browser.close();
    }
    const files = await readdir(out);
    if (files.length !== 28) throw new Error(`Expected 28 stills for ${name}.`);
    for (const file of files) {
      const png = await readFile(join(out, file));
      if (png.length <= 1024 || png.subarray(0, 8).toString('hex') !== '89504e470d0a1a0a') {
        throw new Error(`Invalid screenshot: ${file}`);
      }
    }
    console.log(`${name}: ${files.length} stills`);
  }
  await writeFile(join(values.out, 'capture.json'), JSON.stringify({ origin: origin.origin, buildSha }, null, 2) + '\n');
}

main().catch((error) => {
  console.error(error.message);
  process.exitCode = 1;
});

import { readFileSync } from 'node:fs';
import { expect, test } from '@playwright/test';

// The tags a link preview reads (X, LinkedIn, Discord, search results): one description, the
// live demo's address from the README, and a 1200 x 630 product screenshot served by the page.
test('the page carries a description and a large link preview of the live demo', async ({ page, request }) => {
  const readme = readFileSync(new URL('../../../README.md', import.meta.url), 'utf8');
  const live = readme.match(/^Live demo \(no install\): (https:\/\/\S+)$/m)?.[1];
  expect(live).toBeTruthy();
  const home = `${live!.replace(/\/$/, '')}/`;

  await page.goto('./');
  const meta = (selector: string) => page.locator(`head meta[${selector}]`);
  const description = await meta('name="description"').getAttribute('content');
  expect(description).toMatch(/^Every Heir works out who owns a piece of inherited Georgia land when nobody left a will/);
  expect(description).not.toMatch(/[–—]/);
  await expect(meta('property="og:description"')).toHaveAttribute('content', description!);
  await expect(meta('property="og:title"')).toHaveAttribute('content', 'Every Heir');
  await expect(meta('property="og:type"')).toHaveAttribute('content', 'website');
  await expect(meta('property="og:url"')).toHaveAttribute('content', home);
  await expect(meta('property="og:image"')).toHaveAttribute('content', `${home}og.png`);
  await expect(meta('property="og:image:width"')).toHaveAttribute('content', '1200');
  await expect(meta('property="og:image:height"')).toHaveAttribute('content', '630');
  await expect(meta('property="og:image:alt"')).toHaveAttribute('content', /\S/);
  await expect(meta('name="twitter:card"')).toHaveAttribute('content', 'summary_large_image');
  for (const selector of ['name="description"', 'property="og:url"', 'property="og:image"', 'name="twitter:card"']) {
    await expect(meta(selector)).toHaveCount(1);
  }

  // The image the preview names is the one this build serves: a PNG, 1200 x 630.
  const image = await request.get('./og.png');
  expect(image.ok()).toBe(true);
  const bytes = await image.body();
  expect(bytes.subarray(0, 8).toString('hex')).toBe('89504e470d0a1a0a');
  expect([bytes.readUInt32BE(16), bytes.readUInt32BE(20)]).toEqual([1200, 630]);
  expect(bytes.length).toBeLessThan(300_000);
});

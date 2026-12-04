import { readFileSync } from 'node:fs';
import { expect, test } from 'vitest';

test('fields_and_icons_exist', () => {
  const root = new URL('../public/', import.meta.url);
  const manifest = JSON.parse(readFileSync(new URL('manifest.webmanifest', root), 'utf8'));
  expect(manifest).toMatchObject({
    name: 'Every Heir',
    short_name: 'Every Heir',
    start_url: './',
    scope: './',
    display: 'standalone',
    background_color: '#f4f3eb',
    theme_color: '#1b2625',
    description: expect.stringMatching(/inherit/i),
  });
  expect(manifest.icons).toHaveLength(3);
  expect(manifest.icons.map((icon: { sizes: string; purpose?: string }) =>
    [icon.sizes, icon.purpose ?? 'any'])).toEqual([
    ['192x192', 'any'],
    ['512x512', 'any'],
    ['512x512', 'maskable'],
  ]);

  const html = readFileSync(new URL('../index.html', import.meta.url), 'utf8');
  // With credentials, so a browser can fetch the manifest from a preview behind a login.
  expect(html).toMatch(/rel="manifest" href="\.\/manifest\.webmanifest" crossorigin="use-credentials"/);
  const appleIcon = html.match(/rel="apple-touch-icon" href="\.\/([^"]+)"/)?.[1];
  expect(appleIcon).toBeDefined();

  for (const icon of [...manifest.icons, { src: appleIcon, sizes: '180x180', type: 'image/png' }]) {
    expect(icon.type).toBe('image/png');
    const url = new URL(icon.src, root);
    expect(url.href.startsWith(root.href)).toBe(true);
    const png = readFileSync(url);
    expect(png.subarray(0, 8).toString('hex')).toBe('89504e470d0a1a0a');
    expect(`${png.readUInt32BE(16)}x${png.readUInt32BE(20)}`).toBe(icon.sizes);
  }
});

test('the static page links its outlined wordmark and 1200 by 630 share card', () => {
  const html = readFileSync(new URL('../index.html', import.meta.url), 'utf8');
  const root = new URL('../public/', import.meta.url);
  expect(html).toContain('src="./brand/wordmark.svg"');
  expect(readFileSync(new URL('brand/wordmark.svg', root), 'utf8')).toContain('<path ');
  expect(html).toContain('property="og:image" content="https://every-heir.vercel.app/og.png"');
  const png = readFileSync(new URL('og.png', root));
  expect(png.subarray(0, 8).toString('hex')).toBe('89504e470d0a1a0a');
  expect([png.readUInt32BE(16), png.readUInt32BE(20)]).toEqual([1200, 630]);
});

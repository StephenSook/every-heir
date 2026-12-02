import { existsSync, readFileSync } from 'node:fs';
import { expect, test } from 'vitest';

test('vercel_builds_from_the_repository_root', () => {
  const config = JSON.parse(readFileSync(new URL('../../vercel.json', import.meta.url), 'utf8'));
  expect(config).toMatchObject({
    framework: 'vite',
    installCommand: 'npm --prefix web ci',
    buildCommand: 'npm --prefix web run build',
    outputDirectory: 'web/dist',
  });
  expect(existsSync(new URL('../vercel.json', import.meta.url))).toBe(false);
});

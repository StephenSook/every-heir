import { defineConfig } from '@playwright/test';

const sizes = {
  desktop: { width: 1440, height: 900 },
  phone: { width: 390, height: 844 },
};

export default defineConfig({
  testDir: './tests/e2e',
  testMatch: '**/*.e2e.ts',
  outputDir: './test-results/e2e',
  forbidOnly: Boolean(process.env.CI),
  workers: 2,
  use: { baseURL: 'http://127.0.0.1:4173' },
  projects: [
    ...(['chromium', 'webkit', 'firefox'] as const).flatMap((browserName) =>
      Object.entries(sizes).map(([size, viewport]) => ({
        name: `${browserName}-${size}`,
        testIgnore: '**/subpath.e2e.ts',
        use: { browserName, viewport },
      })),
    ),
    ...([
      ['static-root', 'http://127.0.0.1:4174/'],
      ['static-subpath', 'http://127.0.0.1:4175/every-heir/'],
    ] as const).map(([name, baseURL]) => ({
      name,
      testMatch: /(?:shell|worker|offline|subpath|verify|land|source-pages)\.e2e\.ts$/,
      use: { browserName: 'chromium' as const, baseURL, viewport: sizes.desktop },
    })),
  ],
  webServer: [
    {
      command: 'npm exec -- vite preview --host 127.0.0.1 --port 4173 --strictPort',
      url: 'http://127.0.0.1:4173',
      reuseExistingServer: false,
    },
    {
      command: 'python3 -m http.server 4174 --bind 127.0.0.1 --directory dist',
      url: 'http://127.0.0.1:4174',
      reuseExistingServer: false,
    },
    {
      command: 'python3 tests/fixtures/static-subpath.py',
      url: 'http://127.0.0.1:4175/every-heir/',
      reuseExistingServer: false,
      gracefulShutdown: { signal: 'SIGTERM', timeout: 2000 },
    },
  ],
});

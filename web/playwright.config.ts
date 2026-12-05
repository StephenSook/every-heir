import { defineConfig } from '@playwright/test';
import { basePort, origin } from './tests/e2e/ports';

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
  // On CI, each test records a trace (DOM snapshots, no screencast) and keeps it, with a screenshot,
  // only when the test fails, so a one-off failure can be read from the run's artifact.
  use: {
    baseURL: origin(0),
    trace: process.env.CI ? { mode: 'retain-on-failure', screenshots: false, snapshots: true, sources: false } : 'off',
    screenshot: process.env.CI ? 'only-on-failure' : 'off',
  },
  projects: [
    ...(['chromium', 'webkit', 'firefox'] as const).flatMap((browserName) =>
      Object.entries(sizes).map(([size, viewport]) => ({
        name: `${browserName}-${size}`,
        testIgnore: '**/subpath.e2e.ts',
        use: { browserName, viewport },
      })),
    ),
    ...([
      ['static-root', `${origin(1)}/`],
      ['static-subpath', `${origin(2)}/every-heir/`],
    ] as const).map(([name, baseURL]) => ({
      name,
      testMatch: /(?:shell|worker|offline|subpath|verify|land|source-pages)\.e2e\.ts$/,
      use: { browserName: 'chromium' as const, baseURL, viewport: sizes.desktop },
    })),
  ],
  webServer: [
    {
      command: `npm exec -- vite preview --host 127.0.0.1 --port ${basePort} --strictPort`,
      url: origin(0),
      reuseExistingServer: false,
    },
    {
      command: `python3 -m http.server ${basePort + 1} --bind 127.0.0.1 --directory dist`,
      url: origin(1),
      reuseExistingServer: false,
    },
    {
      command: `python3 tests/fixtures/static-subpath.py ${basePort + 2}`,
      url: `${origin(2)}/every-heir/`,
      reuseExistingServer: false,
      gracefulShutdown: { signal: 'SIGTERM', timeout: 2000 },
    },
  ],
});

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
  projects: (['chromium', 'webkit', 'firefox'] as const).flatMap((browserName) =>
    Object.entries(sizes).map(([size, viewport]) => ({
      name: `${browserName}-${size}`,
      use: { browserName, viewport },
    })),
  ),
  webServer: {
    command: 'npm exec -- vite preview --host 127.0.0.1 --port 4173 --strictPort',
    url: 'http://127.0.0.1:4173',
    reuseExistingServer: false,
  },
});

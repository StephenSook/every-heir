import { defineConfig } from 'vitest/config';

export default defineConfig({
  test: { include: ['tests/perf/replay.perf.ts'], maxWorkers: 1, disableConsoleIntercept: true },
});

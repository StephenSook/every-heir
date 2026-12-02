import { spawnSync } from 'node:child_process';
import { randomBytes } from 'node:crypto';
import { mkdtemp, mkdir, rm, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { expect, test } from 'vitest';

test('counts compressed assets and fails above the budget or without the engine', async () => {
  const build = await mkdtemp(join(tmpdir(), 'every-heir-size-'));
  const script = fileURLToPath(new URL('../scripts/size-check.mjs', import.meta.url));
  const check = () => spawnSync(process.execPath, [script, build], { encoding: 'utf8' });
  try {
    await mkdir(join(build, 'assets'));
    await writeFile(join(build, 'index.html'), '<h1>Test fixture</h1>');
    expect(check().stderr).toContain('exactly one Relate WASM');

    await writeFile(join(build, 'assets/relate_bg-fixture.wasm'), randomBytes(350_000));
    await writeFile(join(build, 'assets/shell.js'), Buffer.alloc(320_000, 'a'));
    const passing = check();
    expect(passing.status, passing.stderr).toBe(0);
    expect(passing.stdout).toMatch(/Relate WASM: 350000 raw, \d+ gzip bytes/);

    await writeFile(join(build, 'assets/extra.js'), randomBytes(300_000));
    const failing = check();
    expect(failing.status).toBe(1);
    expect(failing.stderr).toContain('exceeds 300000 bytes');
  } finally {
    await rm(build, { force: true, recursive: true });
  }
});

import { createHash } from 'node:crypto';
import { execFileSync } from 'node:child_process';
import { mkdtemp, readFile, readdir, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import init, { RelateDb } from '@relate/relate-wasm';
import { build } from 'vite';
import { expect, test } from 'vitest';
import { parseExactJson } from './rational';
import { loadCypher } from './queries';

test('hashes_equal_the_files_in_dist', async () => {
  const outDir = await mkdtemp(join(tmpdir(), 'every-heir-buildjson-'));
  try {
    await build({ logLevel: 'silent', build: { outDir } });
    const receipt = parseExactJson(await readFile(join(outDir, 'build.json'), 'utf8')) as {
      build_sha: string;
      relate_version: string;
      engine_wasm: { path: string; sha256: string; bytes: bigint };
      exports: Record<string, string>;
    };
    const expectedFiles = (await readdir(new URL('../../../data/export/', import.meta.url)))
      .filter((file) => file.endsWith('.json') && file !== 'schema.json' && file !== 'rules-only.json');
    expect(expectedFiles).toHaveLength(9);
    expect(await readdir(join(outDir, 'exports'))).not.toContain('rules-only.json');
    expect(Object.keys(receipt).sort()).toEqual(['build_sha', 'engine_wasm', 'exports', 'relate_version']);
    expect(Object.keys(receipt.exports).sort()).toEqual(expectedFiles.map((file) => `exports/${file}`).sort());
    expect(receipt.build_sha).toBe(execFileSync('git', ['rev-parse', 'HEAD'], { encoding: 'utf8' }).trim());
    expect(receipt.engine_wasm.path).toMatch(/^assets\/relate_bg-[\w-]+\.wasm$/);

    const digest = (bytes: Uint8Array) => createHash('sha256').update(bytes).digest('hex');
    for (const [path, sha] of Object.entries(receipt.exports)) {
      const emitted = await readFile(join(outDir, path));
      const source = await readFile(new URL(`../../../data/export/${path.slice('exports/'.length)}`, import.meta.url));
      expect(emitted.equals(source), path).toBe(true);
      expect(sha, path).toBe(digest(emitted));
    }
    const wasm = await readFile(join(outDir, receipt.engine_wasm.path));
    expect(receipt.engine_wasm.sha256).toBe(digest(wasm));
    expect(Object.keys(receipt.engine_wasm).sort()).toEqual(['bytes', 'path', 'sha256']);
    expect(receipt.engine_wasm.bytes).toBe(BigInt(wasm.byteLength));
    await init({ module_or_path: wasm });
    const db = new RelateDb();
    try {
      const { error, rows } = parseExactJson(db.execute(loadCypher('engine_version'), null)) as {
        error: string | null; rows: { version: string }[];
      };
      expect(error).toBeNull();
      expect(rows).toEqual([{ version: receipt.relate_version }]);
    } finally {
      db.free();
    }
    const cached = await readFile(join(outDir, 'sw.js'), 'utf8');
    for (const path of ['build.json', receipt.engine_wasm.path, ...Object.keys(receipt.exports)]) {
      expect(cached).toContain(path);
    }
  } finally {
    await rm(outDir, { recursive: true, force: true });
  }
}, 15000);

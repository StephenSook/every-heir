import { execFileSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { readFileSync, readdirSync } from 'node:fs';
import init from '@relate/relate-wasm';
import type { Plugin } from 'vite';
import { readRelateVersion } from '../src/engine/version.ts';
import type { BuildReceipt } from '../src/engine/verify.ts';
import { downloads } from '../src/ui/download-paths.ts';
import store from '../src/evidence/store.json' with { type: 'json' };

const repo = new URL('../../', import.meta.url);
const exportsDir = new URL('../../data/export/', import.meta.url);
const versionQuery = new URL('../../cypher/engine_version.cypher', import.meta.url);
const devWasmPath = 'node_modules/@relate/relate-wasm/relate_bg.wasm';

function sha256(bytes: Uint8Array): string {
  return createHash('sha256').update(bytes).digest('hex');
}

function readExports() {
  const manifest = readFileSync(new URL('data/MANIFEST.sha256', repo), 'utf8');
  const pins = new Map(manifest.trimEnd().split('\n').map((line) => {
    const [hash, path] = line.split('  ');
    return [path, hash];
  }));
  const storePath = 'data/every-heir.rl';
  if (store.sha256 !== pins.get(storePath) || store.sha256 !== sha256(readFileSync(new URL(storePath, repo)))) {
    throw new Error('The source store evidence does not match the pinned store.');
  }
  const rulesPath = 'data/export/rules-only.json';
  if (sha256(readFileSync(new URL(rulesPath, repo))) !== pins.get(rulesPath)) {
    throw new Error('The rules-only export does not match its manifest pin.');
  }
  const files = readdirSync(exportsDir)
    .filter((name) => name.endsWith('.json') && name !== 'schema.json' && name !== 'rules-only.json').sort();
  if (files.length === 0) throw new Error('No family exports to ship.');
  return files.map((name) => {
    const bytes = readFileSync(new URL(name, exportsDir));
    if (sha256(bytes) !== pins.get(`data/export/${name}`)) throw new Error(`The export ${name} does not match its manifest pin.`);
    return { path: `exports/${name}`, bytes };
  });
}

export function buildSha(): string {
  const sha = process.env.EVERY_HEIR_BUILD_SHA
    ?? execFileSync('git', ['rev-parse', 'HEAD'], { encoding: 'utf8' }).trim();
  if (!/^[a-f0-9]{40}$/.test(sha)) throw new Error('The build must have a full Git commit SHA.');
  return sha;
}

async function receipt(build_sha: string, path: string, wasm: Uint8Array, files: ReturnType<typeof readExports>) {
  await init({ module_or_path: Uint8Array.from(wasm) });
  return {
    build_sha,
    relate_version: readRelateVersion(readFileSync(versionQuery, 'utf8')),
    engine_wasm: { path, sha256: sha256(wasm), bytes: wasm.byteLength },
    exports: Object.fromEntries(files.map(({ path, bytes }) => [path, sha256(bytes)])),
  } satisfies BuildReceipt;
}

export function buildJson(sha: string): Plugin {
  return {
    name: 'every-heir-build-json',
    async generateBundle(_options, bundle) {
      const engines = Object.values(bundle).filter((file) => /^assets\/relate_bg-[\w-]+\.wasm$/.test(file.fileName));
      const [engine] = engines;
      if (engines.length !== 1 || engine.type !== 'asset' || typeof engine.source === 'string') {
        this.error('Build must emit exactly one hashed Relate WASM asset.');
      }
      const exports = readExports();
      const data = await receipt(sha, engine.fileName, engine.source, exports);
      for (const { path, bytes } of exports) this.emitFile({ type: 'asset', fileName: path, source: bytes });
      // The court check's downloads. readExports has already checked the store against its pin.
      for (const { from, to } of downloads) this.emitFile({ type: 'asset', fileName: to, source: readFileSync(new URL(from, repo)) });
      this.emitFile({ type: 'asset', fileName: 'build.json', source: JSON.stringify(data, null, 2) + '\n' });
    },
    configureServer(server) {
      const wasm = readFileSync(new URL(`../${devWasmPath}`, import.meta.url));
      const wasmPath = `assets/relate_bg-${sha256(wasm).slice(0, 16)}.wasm`;
      server.middlewares.use(async (request, response, next) => {
        const path = request.url?.split('?')[0];
        if (path === `/${wasmPath}`) {
          response.setHeader('Content-Type', 'application/wasm');
          response.end(wasm);
          return;
        }
        const download = downloads.find(({ to }) => `/${to}` === path);
        if (download) {
          response.setHeader('Content-Type', 'application/octet-stream');
          response.end(readFileSync(new URL(download.from, repo)));
          return;
        }
        if (path !== '/build.json' && !path?.startsWith('/exports/')) return next();
        try {
          const exports = readExports();
          response.setHeader('Content-Type', 'application/json');
          if (path === '/build.json') {
            response.end(JSON.stringify(await receipt(sha, wasmPath, wasm, exports)));
            return;
          }
          const file = exports.find((file) => `/${file.path}` === path);
          if (!file) return next();
          response.end(file.bytes);
        } catch (error) {
          next(error);
        }
      });
    },
  };
}

import { readFile, readdir } from 'node:fs/promises';
import { join, relative } from 'node:path';
import { fileURLToPath } from 'node:url';
import { gzipSync } from 'node:zlib';

const budget = 300_000;
const onDemand = ['source-pages.json', 'og.png'];
const dist = process.argv[2] ?? fileURLToPath(new URL('../dist/', import.meta.url));
const files = (await readdir(dist, { recursive: true, withFileTypes: true })).filter((file) => file.isFile());
const paths = files.map((file) => relative(dist, join(file.parentPath, file.name)));
const engines = paths.filter((path) => /^assets[/\\]relate_bg-[\w-]+\.wasm$/.test(path));
if (engines.length !== 1) throw new Error('Expected exactly one Relate WASM file.');
if (!paths.includes('index.html') || paths.length < 3) throw new Error('The build is missing its app shell.');
for (const path of onDemand) {
  if (!paths.includes(path)) throw new Error(`Missing on-demand file: ${path}`);
}

const worker = await readFile(join(dist, 'sw.js'), 'utf8');
// Workbox embeds the URL list as JSON with bare object keys after minification.
const manifests = [...worker.matchAll(/\[\s*\{\s*(?:url|"url")\s*:[^\]]*\]/g)];
if (manifests.length !== 1) throw new Error('Could not read the Workbox precache manifest.');
const entries = JSON.parse(manifests[0][0].replace(/([{,]\s*)(url|revision)(?=\s*:)/g, '$1"$2"'));
const precachePaths = entries.map((entry) => {
  const url = typeof entry === 'string' ? entry : entry.url;
  return decodeURIComponent(new URL(url, 'https://build.invalid/').pathname);
});
if (!precachePaths.includes('/index.html')) throw new Error('The Workbox precache manifest is missing index.html.');
for (const path of onDemand) {
  if (precachePaths.some((url) => url.endsWith(`/${path}`))) throw new Error(`On-demand file is precached: ${path}`);
}

let appBytes = 0;
let onDemandBytes = 0;
for (const path of paths.sort()) {
  const bytes = await readFile(join(dist, path));
  const gzipBytes = gzipSync(bytes).length;
  if (path === engines[0]) {
    if (bytes.length === 0) throw new Error('The Relate WASM file is empty.');
    console.log(`Relate WASM: ${bytes.length} raw, ${gzipBytes} gzip bytes`);
  } else if (onDemand.includes(path)) {
    onDemandBytes += Math.min(bytes.length, gzipBytes);
  } else {
    appBytes += Math.min(bytes.length, gzipBytes);
  }
}

// Count the whole offline precache plus the service worker, so even its cold
// install is covered. Use the smaller of gzip or identity for each file.
console.log(`App: ${appBytes} bytes across ${paths.length - 1 - onDemand.length} files (budget ${budget})`);
console.log(`On demand: ${onDemandBytes} bytes across ${onDemand.length} files (not precached, not capped)`);
if (appBytes > budget) {
  console.error(`The app exceeds ${budget} bytes without the Relate engine.`);
  process.exitCode = 1;
}

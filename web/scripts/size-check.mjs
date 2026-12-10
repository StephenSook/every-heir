import { readFile, readdir } from 'node:fs/promises';
import { join, relative } from 'node:path';
import { fileURLToPath } from 'node:url';
import { gzipSync } from 'node:zlib';

const budget = 300_000;
// Deployed but never precached: a file name, or a pattern for hashed names.
// The worked example's map: its shapes, and the component with its styles (StateLand imports it).
const onDemand = ['source-pages.json', 'og.png', 'us-states.json', /^assets\/StateMap-[\w-]+\.js$/,
  /^assets\/StateMap-[\w-]+\.css$/, /^assets\/[^/]+\.woff$/];
// The court check's downloads: deployed, never precached, and only fetched when someone saves one.
const downloads = /^downloads[/\\]/;
const onDemandMatch = (path) => downloads.test(path)
  || onDemand.some((rule) => typeof rule === 'string' ? path === rule : rule.test(path));
const dist = process.argv[2] ?? fileURLToPath(new URL('../dist/', import.meta.url));
const files = (await readdir(dist, { recursive: true, withFileTypes: true })).filter((file) => file.isFile());
const paths = files.map((file) => relative(dist, join(file.parentPath, file.name)));
const engines = paths.filter((path) => /^assets[/\\]relate_bg-[\w-]+\.wasm$/.test(path));
if (engines.length !== 1) throw new Error('Expected exactly one Relate WASM file.');
if (!paths.includes('index.html') || paths.length < 3) throw new Error('The build is missing its app shell.');
for (const rule of onDemand) {
  const found = typeof rule === 'string' ? paths.includes(rule) : paths.some((path) => rule.test(path));
  if (!found) throw new Error(`Missing on-demand file: ${rule}`);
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
for (const url of precachePaths) {
  const path = url.replace(/^\//, '');
  if (onDemandMatch(path)) throw new Error(`On-demand file is precached: ${path}`);
}

let appBytes = 0;
let onDemandBytes = 0;
let onDemandFiles = 0;
for (const path of paths.sort()) {
  const bytes = await readFile(join(dist, path));
  const gzipBytes = gzipSync(bytes).length;
  if (path === engines[0]) {
    if (bytes.length === 0) throw new Error('The Relate WASM file is empty.');
    console.log(`Relate WASM: ${bytes.length} raw, ${gzipBytes} gzip bytes`);
  } else if (onDemandMatch(path)) {
    onDemandBytes += Math.min(bytes.length, gzipBytes);
    onDemandFiles += 1;
  } else {
    appBytes += Math.min(bytes.length, gzipBytes);
  }
}

// Count the whole offline precache plus the service worker, so even its cold
// install is covered. Use the smaller of gzip or identity for each file.
console.log(`App: ${appBytes} bytes across ${paths.length - 1 - onDemandFiles} files (budget ${budget})`);
console.log(`On demand: ${onDemandBytes} bytes across ${onDemandFiles} files (not precached, not capped)`);
if (appBytes > budget) {
  console.error(`The app exceeds ${budget} bytes without the Relate engine.`);
  process.exitCode = 1;
}

import { readFile, readdir } from 'node:fs/promises';
import { join, relative } from 'node:path';
import { fileURLToPath } from 'node:url';
import { gzipSync } from 'node:zlib';

const budget = 300_000;
const dist = process.argv[2] ?? fileURLToPath(new URL('../dist/', import.meta.url));
const files = (await readdir(dist, { recursive: true, withFileTypes: true })).filter((file) => file.isFile());
const paths = files.map((file) => relative(dist, join(file.parentPath, file.name)));
const engines = paths.filter((path) => /^assets[/\\]relate_bg-[\w-]+\.wasm$/.test(path));
if (engines.length !== 1) throw new Error('Expected exactly one Relate WASM file.');
if (!paths.includes('index.html') || paths.length < 3) throw new Error('The build is missing its app shell.');

let appBytes = 0;
for (const path of paths.sort()) {
  const bytes = await readFile(join(dist, path));
  const gzipBytes = gzipSync(bytes).length;
  if (path === engines[0]) {
    if (bytes.length === 0) throw new Error('The Relate WASM file is empty.');
    console.log(`Relate WASM: ${bytes.length} raw, ${gzipBytes} gzip bytes`);
  } else {
    appBytes += Math.min(bytes.length, gzipBytes);
  }
}

// Count the whole offline precache plus the service worker, so even its cold
// install is covered. Use the smaller of gzip or identity for each file.
console.log(`App: ${appBytes} bytes across ${paths.length - 1} files (budget ${budget})`);
if (appBytes > budget) {
  console.error(`The app exceeds ${budget} bytes without the Relate engine.`);
  process.exitCode = 1;
}

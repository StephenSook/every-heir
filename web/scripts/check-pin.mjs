import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const readJson = (path) => JSON.parse(readFileSync(new URL(path, import.meta.url), 'utf8'));
const manifest = readJson('../package.json');
const lock = readJson('../package-lock.json');
const pins = { ...manifest.dependencies, ...manifest.devDependencies };

assert(Object.keys(pins).length > 0, 'No direct dependencies to verify');
for (const [name, version] of Object.entries(pins)) {
  const path = `node_modules/${name}`;
  assert.match(version, /^\d+\.\d+\.\d+$/, `${name} must have an exact pin`);
  assert.equal(
    lock.packages[''].dependencies?.[name] ?? lock.packages[''].devDependencies?.[name],
    version,
    `${name} lockfile root pin`,
  );
  assert.equal(lock.packages[path]?.version, version, `${name} lockfile resolved version`);
  assert.equal(readJson(`../${path}/package.json`).version, version, `${name} installed version`);
}
console.log(`Verified ${Object.keys(pins).length} exact dependency pins`);

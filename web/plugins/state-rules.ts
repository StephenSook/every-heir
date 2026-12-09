import { createHash } from 'node:crypto';
import { readFileSync, readdirSync } from 'node:fs';
import { join, relative, sep } from 'node:path';
import { fileURLToPath } from 'node:url';
import receipt from '../src/engine/state-checks.json' with { type: 'json' };

const root = fileURLToPath(new URL('../../', import.meta.url));

// Vercel builds with Node only. Fail the build if any input to the Python release verdict moved.
export function checkStateRules() {
  const ruleFiles = readdirSync(join(root, 'rules')).filter((file) => file.endsWith('.json'));
  const sources = readdirSync(join(root, 'docs/states/sources'), { recursive: true, withFileTypes: true })
    .filter((entry) => entry.isFile()).map(({ parentPath, name }) => relative(root, join(parentPath, name)).split(sep).join('/'));
  const paths = [
    ...sources, ...ruleFiles.map((name) => `rules/${name}`),
    'src/everyheir/rules.py', 'src/everyheir/quotes.py', 'src/everyheir/states/rules.py',
  ];
  const pins: Record<string, string> = receipt.inputs;
  if (paths.length !== Object.keys(pins).length || paths.some((path) =>
    createHash('sha256').update(readFileSync(join(root, path))).digest('hex') !== pins[path])) {
    throw new Error('Regenerate the web state checks with web/scripts/generate-state-checks.py.');
  }
}

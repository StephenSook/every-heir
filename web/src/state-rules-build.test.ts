import { cpSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { expect, test, vi } from 'vitest';
import { checkStateRules } from '../plugins/state-rules';
import receipt from './engine/state-checks.json';

const root = fileURLToPath(new URL('../../', import.meta.url));
const receiptPath = 'web/src/engine/state-checks.json';
const scriptPath = 'web/scripts/generate-state-checks.py';

test('the build rejects edited state quotes and person checks with the original input hashes', () => {
  const copy = mkdtempSync(join(tmpdir(), 'every-heir-state-checks-'));
  try {
    for (const path of [
      'rules', 'sources', 'docs/states/sources', 'src/everyheir',
      receiptPath, scriptPath,
    ]) {
      const target = join(copy, path);
      mkdirSync(dirname(target), { recursive: true });
      cpSync(join(root, path), target, { recursive: true });
    }
    expect(() => checkStateRules(copy)).not.toThrow();

    const output = join(copy, receiptPath);
    const original = readFileSync(output, 'utf8');
    const florida = receipt.states.FL[0];
    for (const [before, after] of [
      [JSON.stringify(florida.quotes[0].text), '"Edited quote"'],
      [`"person_checked": ${florida.person_checked}`, `"person_checked": ${!florida.person_checked}`],
    ]) {
      const altered = original.replace(before, after);
      expect(altered).not.toBe(original);
      writeFileSync(output, altered);
      expect(() => checkStateRules(copy)).toThrow(
        `Could not verify ${receiptPath}. Run python3 -I ${scriptPath} from the repo root to regenerate it.`,
      );
    }
  } finally {
    rmSync(copy, { recursive: true, force: true });
  }
});

test('the build fails closed when Python is missing', () => {
  vi.stubEnv('PATH', '');
  try {
    expect(() => checkStateRules()).toThrow(`Python 3 is required to verify ${receiptPath}.`);
  } finally {
    vi.unstubAllEnvs();
  }
});

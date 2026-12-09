import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const repoRoot = fileURLToPath(new URL('../../', import.meta.url));
const script = 'web/scripts/generate-state-checks.py';
const generated = 'the state rule files in web/src/engine';

export function checkStateRules(root = repoRoot) {
  const result = spawnSync('python3', ['-I', '-B', script, '--check'], {
    cwd: root,
    encoding: 'utf8',
  });
  if (result.error) {
    throw new Error(`Python 3 is required to verify ${generated}. Make sure python3 is on PATH. ${result.error.message}`);
  }
  if (result.status !== 0) {
    const detail = result.stderr.trim() || `Python exited with ${result.signal ?? result.status}.`;
    throw new Error(`Could not verify ${generated}. Run python3 -I ${script} from the repo root to regenerate them.\n${detail}`);
  }
}

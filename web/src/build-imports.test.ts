import { readdirSync, readFileSync } from 'node:fs';
import { join, relative } from 'node:path';
import { fileURLToPath } from 'node:url';
import ts from 'typescript';
import { expect, test } from 'vitest';

test('the Vite config and plugins import no native Relate', () => {
  const root = fileURLToPath(new URL('../', import.meta.url));
  const plugins = readdirSync(join(root, 'plugins'), { recursive: true, withFileTypes: true })
    .filter((entry) => entry.isFile())
    .map((entry) => join(entry.parentPath, entry.name));
  const files = [join(root, 'vite.config.ts'), ...plugins];
  const nativeImports = files.flatMap((file) => {
    const source = readFileSync(file, 'utf8');
    return ts.preProcessFile(source, true, true).importedFiles
      .filter(({ fileName }) => fileName === '@relate/relate' || fileName.startsWith('@relate/relate/'))
      .map(({ fileName }) => `${relative(root, file)} imports ${fileName}`);
  });

  expect(nativeImports).toEqual([]);
});

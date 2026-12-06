import { readdirSync, readFileSync } from 'node:fs';
import { join, relative } from 'node:path';
import { fileURLToPath } from 'node:url';
import ts from 'typescript';
import { expect, test } from 'vitest';
import { loadCypher, loadedCypherFiles } from './queries';

test('loads_every_cypher_file_the_python_loader_lists', () => {
  // Python's loader resolves cypher/<name>.cypher from the repository root.
  const directory = new URL('../../../cypher/', import.meta.url);
  const engine = readdirSync(directory).filter((name) => name.endsWith('.cypher'));
  // The questions asked of a committed store, which Ask offers as presets.
  const questions = readdirSync(new URL('questions/', directory))
    .filter((name) => name.endsWith('.cypher')).map((name) => `questions/${name}`);
  expect(engine.length).toBeGreaterThanOrEqual(32);
  expect(questions).toContain('questions/owner_route.cypher');
  const files = [...engine, ...questions].sort();
  expect(loadedCypherFiles()).toEqual(files);

  for (const file of files) {
    expect(loadCypher(file.slice(0, -'.cypher'.length)), file)
      .toBe(readFileSync(new URL(file, directory), 'utf8'));
  }
  expect(() => loadCypher('missing_query')).toThrow('Unknown Cypher file');
});

test('execute takes Cypher from shared files', () => {
  const root = fileURLToPath(new URL('../../', import.meta.url));
  const files = readdirSync(join(root, 'src'), { recursive: true, withFileTypes: true })
    .filter((entry) => entry.isFile() && /\.[cm]?[jt]sx?$/.test(entry.name))
    .map((entry) => join(entry.parentPath, entry.name))
    .sort();
  expect(files.length).toBeGreaterThan(0);

  const violations = files.flatMap((file) => {
    const source = ts.createSourceFile(file, readFileSync(file, 'utf8'), ts.ScriptTarget.Latest, true);
    const lines: string[] = [];
    function visit(node: ts.Node): void {
      if (ts.isCallExpression(node)) {
        const callee = node.expression;
        let statement: ts.Expression | undefined;
        if (ts.isIdentifier(callee) && callee.text === 'execute') {
          statement = node.arguments[1];
        } else if ((ts.isPropertyAccessExpression(callee) && callee.name.text === 'execute')
          || (ts.isElementAccessExpression(callee) && ts.isStringLiteralLike(callee.argumentExpression)
            && callee.argumentExpression.text === 'execute')) {
          statement = node.arguments[0];
        }
        while (statement && ts.isParenthesizedExpression(statement)) statement = statement.expression;
        if (statement && (ts.isStringLiteralLike(statement) || ts.isTemplateExpression(statement))) {
          const { line } = source.getLineAndCharacterOfPosition(statement.getStart(source));
          lines.push(`${relative(root, file)}:${line + 1} passes inline Cypher to execute()`);
        }
      }
      ts.forEachChild(node, visit);
    }
    visit(source);
    return lines;
  });

  expect(violations).toEqual([]);
});

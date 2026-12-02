import { readdirSync, readFileSync } from 'node:fs';
import { expect, test } from 'vitest';
import { loadCypher, loadedCypherFiles } from './queries';

test('loads_every_cypher_file_the_python_loader_lists', () => {
  // Python's loader resolves cypher/<name>.cypher from the repository root.
  const directory = new URL('../../../cypher/', import.meta.url);
  const files = readdirSync(directory).filter((name) => name.endsWith('.cypher')).sort();
  expect(files.length).toBeGreaterThanOrEqual(32);
  expect(loadedCypherFiles()).toEqual(files);

  for (const file of files) {
    expect(loadCypher(file.slice(0, -'.cypher'.length)), file)
      .toBe(readFileSync(new URL(file, directory), 'utf8'));
  }
  expect(() => loadCypher('missing_query')).toThrow('Unknown Cypher file');
});

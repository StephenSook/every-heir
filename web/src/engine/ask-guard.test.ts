import { readFileSync } from 'node:fs';
import { expect, test } from 'vitest';
import { askPresets } from '../ui/AskGraph';
import { unboundedPath, unboundedPathMessage } from './ask-guard';

test.each([
  'MATCH p = (a)-[*]-(b) RETURN count(p)',
  'MATCH (a)-[*2..]->(b) RETURN b',
  'MATCH (a)-[*..]->(b) RETURN b',
  'MATCH (a)-[:CHILD_OF*]->(b) RETURN b',
  'MATCH (a)-[r:CHILD_OF|MARRIED * 1 .. ]->(b) RETURN b',
  'MATCH (a)-[:CHILD_OF]->{1,}(b) RETURN b',
  'MATCH (a)-[:CHILD_OF]->{ , }(b) RETURN b',
  'MATCH ((a)-[:CHILD_OF]->(b))+ RETURN count(*)',
  'MATCH (a)-[:CHILD_OF]->+(b) RETURN b',
  'MATCH (a)-[:CHILD_OF]-*(b) RETURN b',
  'MATCH ((a)-[:CHILD_OF]->(b)) * (c) RETURN c',
])('refuses a path with no upper bound: %s', (statement) => {
  expect(unboundedPath(statement)).toBe(true);
});

test.each([
  'MATCH p = (a)-[*..6]-(b) RETURN count(p)',
  'MATCH (a)-[*1..30]->(b) RETURN b',
  'MATCH (a)-[*3]->(b) RETURN b',
  'MATCH (a)-[:CHILD_OF*1..30]->(b) RETURN b',
  'MATCH (a)-[:CHILD_OF]->{1,30}(b) RETURN b',
  'MATCH (a)-[:CHILD_OF]->{2}(b) RETURN b',
  'MATCH (a), (b), (c), (d) RETURN count(*) AS rows',
  'MATCH (p:Person) RETURN p.name, 2 * 3 + 1 AS n',
  "MATCH (p:Person {name: '[*] not a path'}) RETURN p",
  'MATCH (p:Person {name: "-[*]-"}) RETURN p',
  'MATCH (p:Person) // a comment with -[*]- in it\nRETURN p',
  'MATCH (p:Person) /* -[:CHILD_OF*]-> and {1,} */ RETURN p',
  'MATCH (`odd-[*]-name`:Person) RETURN 1',
  'MATCH (g)-[:PASSED_TO]->{0,30}(o:Person) RETURN o',
  'RETURN (a / b) * (c / d) AS x',
  'RETURN [x IN [1, 2] | x * 2] AS y',
])('allows a bounded or path-free query: %s', (statement) => {
  expect(unboundedPath(statement)).toBe(false);
});

test('the refusal names the fix and the app own bound', () => {
  expect(unboundedPathMessage).toContain('[*..6]');
  expect(unboundedPathMessage).toContain('30 generations');
  expect(unboundedPathMessage).not.toMatch(/[;\u2014]/);
});

test('every Ask preset passes the guard', () => {
  for (const { file } of askPresets) {
    const statement = readFileSync(new URL(`../../../cypher/${file}`, import.meta.url), 'utf8');
    expect(unboundedPath(statement), file).toBe(false);
  }
});

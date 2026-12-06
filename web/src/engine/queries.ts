// The engine's statements, cypher/*.cypher, and the questions asked of a committed store,
// cypher/questions/*.cypher, which Ask the graph offers as presets.
const shared = import.meta.glob<string>(['../../../cypher/*.cypher', '../../../cypher/questions/*.cypher'], {
  query: '?raw',
  import: 'default',
  eager: true,
});
const folder = '../../../cypher/';

// Each file by its path under cypher/, such as holdings.cypher or questions/owner_route.cypher.
export function loadedCypherFiles(): string[] {
  return Object.keys(shared).map((path) => path.slice(folder.length)).sort();
}

export function loadCypher(name: string): string {
  const statement = shared[`${folder}${name}.cypher`];
  if (statement === undefined) throw new Error(`Unknown Cypher file: ${name}`);
  return statement;
}

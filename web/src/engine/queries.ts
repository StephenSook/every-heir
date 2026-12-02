const shared = import.meta.glob<string>('../../../cypher/*.cypher', {
  query: '?raw',
  import: 'default',
  eager: true,
});

export function loadCypher(name: string): string {
  const statement = shared[`../../../cypher/${name}.cypher`];
  if (statement === undefined) throw new Error(`Unknown Cypher file: ${name}`);
  return statement;
}

import { readFileSync } from 'node:fs';
import { expect, test } from 'vitest';
import { withReplayWorker } from '../../tests/fixtures/replay-worker';
import type { WorkerRequest, WorkerResponse } from './protocol';
import { loadCypher } from './queries';

const source = readFileSync(new URL('../../../data/export/reed-v-norman.json', import.meta.url), 'utf8');

test('the worker serializes Reed paths as ordered graph records with exact shares', async () => {
  await withReplayWorker<WorkerRequest, WorkerResponse>(async (send) => {
    expect(await send({ kind: 'init' })).toMatchObject({ kind: 'ready' });
    expect(await send({ kind: 'load_family', export: source })).toMatchObject({ kind: 'loaded' });
    expect(await send({ kind: 'replay' })).toMatchObject({ kind: 'replayed' });
    const result = await send({ kind: 'ask', parameters: { tract: 'reed-premises' },
      statement: "MATCH p = (:Tract {id: $tract})<-[:HELD]-(:Person)-[:PASSED_TO]->{0,30}(o:Person {id: 'jc-reed'}) RETURN p",
    });
    const node = (label: string, id: string, name: string) =>
      ({ kind: 'node', labels: [label], properties: { id, name } });
    const link = (type: string, den: bigint) =>
      ({ kind: 'relationship', type, start_node: expect.any(BigInt), end_node: expect.any(BigInt), properties: { num: 1n, den } });
    const origin = [
      node('Tract', 'reed-premises', 'the premises in dispute, Catoosa County'),
      link('HELD', 1n),
      node('Person', 'jj-reed', 'J. J. Reed'),
    ];
    const owner = node('Person', 'jc-reed', 'J. C. Reed');
    expect(result).toMatchObject({ kind: 'ask_result', columns: ['p'], cut: 0 });
    if (result.kind !== 'ask_result') throw new Error('Expected the Reed paths');
    expect(result.rows).toHaveLength(2);
    const pathOfLength = (length: number) => result.rows.find(({ p }) => Array.isArray(p) && p.length === length)?.p;
    expect(pathOfLength(5)).toMatchObject([...origin, link('PASSED_TO', 2n), owner]);
    expect(pathOfLength(7)).toMatchObject([...origin, link('PASSED_TO', 2n),
      node('Person', 'rachel-norman-reed', 'Rachel Norman Reed'), link('PASSED_TO', 4n), owner]);

    const single = await send({ kind: 'ask', parameters: {},
      statement: "MATCH p = (o:Person {id: 'jc-reed'}) RETURN p, [o] AS people",
    });
    expect(single).toMatchObject({ kind: 'ask_result', rows: [{ p: [owner], people: [owner] }] });
    if (single.kind !== 'ask_result') throw new Error('Expected a one-node path');
    expect(single.rows[0].p).toEqual(single.rows[0].people);
  });
}, 15000);

test('the worker reads the live graph and refuses writes without changing it', async () => {
  await withReplayWorker<WorkerRequest, WorkerResponse>(async (send) => {
    expect(await send({ kind: 'init' })).toMatchObject({ kind: 'ready' });
    expect(await send({ kind: 'load_family', export: source })).toMatchObject({ kind: 'loaded' });
    expect(await send({ kind: 'replay' })).toMatchObject({ kind: 'replayed' });

    const ask = (statement: string, parameters: Record<string, string> = {}) => send({ kind: 'ask', statement, parameters });
    const nodes = 'MATCH (n) RETURN count(n) AS nodes';
    const links = 'MATCH ()-[r]->() RETURN count(r) AS links';
    const person = 'MATCH (p:Person {id: $x}) RETURN p.name AS name';
    const jj = { x: 'jj-reed' };
    const beforeNodes = await ask(nodes);
    const beforeLinks = await ask(links);
    expect(beforeNodes).toMatchObject({ kind: 'ask_result', rows: [{ nodes: expect.any(BigInt) }] });
    expect(beforeLinks).toMatchObject({ kind: 'ask_result', rows: [{ links: expect.any(BigInt) }] });
    if (beforeNodes.kind !== 'ask_result' || beforeLinks.kind !== 'ask_result') throw new Error('Expected graph counts');
    expect(beforeNodes.rows[0].nodes).toBeGreaterThan(0n);
    expect(beforeLinks.rows[0].links).toBeGreaterThan(0n);
    const beforePerson = await ask(person, jj);
    expect(beforePerson).toMatchObject({ kind: 'ask_result', rows: [{ name: 'J. J. Reed' }] });

    for (const statement of [
      "CREATE (:Person {id: 'extra'})",
      "MATCH (p:Person {id: $x}) SET p.name = 'Changed' RETURN p.name",
      'MATCH (p:Person {id: $x}) DETACH DELETE p',
      "MERGE (:Person {id: 'extra'})",
      'MATCH (p:Person {id: $x}) REMOVE p.name',
      "LOAD CSV FROM 'https://example.invalid/facts.csv' AS row RETURN row",
      "CALL db.createLabel('Extra')",
      "CALL { CREATE (:Person {id: 'extra'}) RETURN 1 AS n } RETURN n",
      // GQL's INSERT writes as CREATE does.
      "INSERT (:Person {id: 'extra', name: 'Extra'})",
      "MATCH (p:Person {id: $x}), (q:Person {id: 'jc-reed'}) INSERT (q)-[:CHILD_OF]->(p)",
      'CALL tx.setMetaData({private: true})',
    ]) {
      expect(await ask(statement, jj), statement).toMatchObject({ kind: 'ask_error', code: 'read_only' });
      expect(await ask(nodes)).toEqual(beforeNodes);
      expect(await ask(links)).toEqual(beforeLinks);
      expect(await ask(person, jj)).toEqual(beforePerson);
    }

    expect(await ask('this is not cypher')).toMatchObject({
      kind: 'ask_error', code: 'query_error', message: expect.stringContaining('unexpected token "this"'),
    });
    expect(await ask('RETURN 1; CREATE (:Person)')).toMatchObject({
      kind: 'ask_error', code: 'query_error', message: expect.stringContaining('syntax error'),
    });
    expect(await ask(nodes)).toEqual(beforeNodes);
    expect(await ask(loadCypher('deaths'))).toMatchObject({
      kind: 'ask_result', columns: ['id', 'name', 'settled'], rows: expect.arrayContaining([{ id: 'jj-reed', name: 'J. J. Reed', settled: true }]),
    });
    expect(await ask(loadCypher('engine_version'))).toMatchObject({ kind: 'ask_result', rows: [{ version: '1.5.0' }] });
    expect(await ask("RETURN 'SET, CREATE, CALL' AS text")).toMatchObject({ kind: 'ask_result', rows: [{ text: 'SET, CREATE, CALL' }] });

    // Preset text comes from the worker's own copy of cypher/.
    expect(await send({ kind: 'ask_preset', file: 'deaths.cypher' })).toEqual({
      kind: 'ask_preset', file: 'deaths.cypher', statement: loadCypher('deaths'),
    });
    for (const file of ['../README.md', 'missing.cypher']) {
      expect(await send({ kind: 'ask_preset', file })).toEqual({
        kind: 'ask_error', code: 'query_error', message: `Unknown Cypher file: ${file}`,
      });
    }
    expect(await ask(nodes)).toEqual(beforeNodes);

    const asof = '1919-12-31';
    const holdings = await send({ kind: 'holdings', asof });
    if (holdings.kind !== 'holdings') throw new Error('Expected land shares');
    const reed = holdings.rows.find(({ owner }) => owner === 'jc-reed');
    if (!reed) throw new Error('Expected J. C. Reed on the land page date');
    const rawHoldings = await ask(loadCypher('holdings'), { tract: reed.tract, as_of: asof });
    expect(rawHoldings).toMatchObject({ kind: 'ask_result', rows: expect.arrayContaining([
      expect.objectContaining({ owner: reed.owner, num: String(reed.num), den: String(reed.den) }),
    ]) });
    // The route preset, from cypher/questions/, on the page's own replay: Rachel is J. J. Reed's
    // widow and still alive on this date, J. C. Reed his child.
    const routeFile = 'questions/owner_route.cypher';
    expect(await send({ kind: 'ask_preset', file: routeFile })).toEqual({
      kind: 'ask_preset', file: routeFile, statement: loadCypher('questions/owner_route'),
    });
    const routes = await ask(loadCypher('questions/owner_route'), { tract: reed.tract, as_of: asof });
    expect(routes).toMatchObject({ kind: 'ask_result', rows: [
      expect.objectContaining({ owner: 'jc-reed', first_holder: 'jj-reed', steps: 'J. J. Reed, parent of J. C. Reed' }),
      expect.objectContaining({ owner: 'rachel-norman-reed', steps: 'J. J. Reed, married to Rachel Norman Reed' }),
    ] });

    const large = await ask('UNWIND range(1, 105) AS n RETURN n ORDER BY n');
    expect(large).toMatchObject({ kind: 'ask_result', columns: ['n'], cut: 5 });
    if (large.kind !== 'ask_result') throw new Error('Expected a result table');
    expect(large.rows).toHaveLength(100);
    expect(large.rows.at(-1)).toEqual({ n: 100n });
  });
}, 15000);

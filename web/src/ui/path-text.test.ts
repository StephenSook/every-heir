import { readFileSync } from 'node:fs';
import { expect, test } from 'vitest';
import { withReplayWorker } from '../../tests/fixtures/replay-worker';
import type { WorkerRequest, WorkerResponse } from '../engine/protocol';
import { parseExport } from '../engine/verify';
import { formatPathLine } from './path-text';

test('shows the running share on J. C. Reed\'s second line in 1920', async () => {
  const source = readFileSync(new URL('../../../data/export/reed-v-norman.json', import.meta.url), 'utf8');
  const reed = parseExport(source);
  const names = new Map(reed.facts.people.map(({ id, name }) => [id, name]));

  await withReplayWorker<WorkerRequest, WorkerResponse>(async (send) => {
    expect(await send({ kind: 'init' })).toMatchObject({ kind: 'ready' });
    expect(await send({ kind: 'load_family', export: source })).toMatchObject({ kind: 'loaded' });
    expect(await send({ kind: 'replay' })).toMatchObject({ kind: 'replayed' });
    const snapshot = await send({ kind: 'holdings', asof: '1920-12-31' });
    if (snapshot.kind !== 'holdings') throw new Error(`Expected holdings, got ${snapshot.kind}`);
    const line = snapshot.paths.find(({ owner }) => owner === 'jc-reed')!.lines[1];
    const { transfers, factors, product } = formatPathLine(line, names);

    expect(transfers).toEqual(["× 1/2 of J. J. Reed's 1/1", "× 1/4 of Rachel Norman Reed's 1/2"]);
    expect(`${factors} = ${product}`).toBe('1/1 × 1/2 × 1/4 = 1/8');
  });
}, 15000);

import { readFileSync } from 'node:fs';
import { expect, test } from 'vitest';
import { withReplayWorker } from '../../tests/fixtures/replay-worker';
import type { WorkerRequest, WorkerResponse } from './protocol';
import { aliveWithoutDeath } from './what-if';
import { expectedHoldings, parseExport } from './verify';

const source = readFileSync(new URL('../../../data/export/reed-v-norman.json', import.meta.url), 'utf8');
const reed = parseExport(source);
const rachel = reed.facts.people.find(({ id }) => id === 'rachel-norman-reed')!;

test('a what-if tries one death change on a copy and leaves the family graph as it was', async () => {
  await withReplayWorker<WorkerRequest, WorkerResponse>(async (send) => {
    await send({ kind: 'init' });
    await send({ kind: 'load_family', export: source });
    expect(await send({ kind: 'replay' })).toMatchObject({ kind: 'replayed' });

    // No recorded death for Rachel Norman Reed: her half stays with her, as before her death. She
    // is still known alive on 1919-12-31, the day before her death range, so J. J. Reed's estate
    // can still count her as outliving him.
    expect(aliveWithoutDeath(rachel)).toBe('1919-12-31');
    const removed = await send({ kind: 'what_if', person: rachel.id, died: null, alive_on: aliveWithoutDeath(rachel), asof: '1920-12-31' });
    if (removed.kind !== 'what_if') throw new Error(JSON.stringify(removed));
    expect(removed.before.rows).toEqual(expectedHoldings(reed, '1920-12-31'));
    expect(removed.after.rows).toEqual(expectedHoldings(reed, '1899-12-31'));
    expect(removed.death).toBeUndefined();
    // The copy loads every rule era; the family's graph is the same size before and after.
    expect(removed.graph.after).toEqual(removed.graph.before);
    expect(removed.graph.during.nodes).toBeGreaterThan(removed.graph.before.nodes);

    // Her death moved to its own recorded range settles again to the recorded owners.
    const same = await send({ kind: 'what_if', person: rachel.id, died: [rachel.died_from!, rachel.died_to!], asof: '1920-12-31' });
    if (same.kind !== 'what_if') throw new Error(JSON.stringify(same));
    expect(same.after.rows).toEqual(same.before.rows);
    expect(same.death).toMatchObject({ person: rachel.id, settled: true });

    // Moved to 1921 she still dies under the 1863 law, and every share is the same.
    const later = await send({ kind: 'what_if', person: rachel.id, died: ['1921-06-01', '1921-06-01'], asof: '1921-06-01' });
    if (later.kind !== 'what_if') throw new Error(JSON.stringify(later));
    expect(later.death).toMatchObject({ person: rachel.id, settled: true, era: 'ga-1863-widow-elects' });
    expect(later.after.rows).toEqual(later.before.rows);

    // Moved before J. J. Reed's death, he would be the surviving spouse, and the 1863 law covers a
    // widow only: the engine refuses rather than guess.
    expect(await send({ kind: 'what_if', person: rachel.id, died: ['1897-06-01', '1897-06-01'], asof: '1920-12-31' }))
      .toMatchObject({ kind: 'refused', code: 'spouse_not_covered', reasons: [{ about: 'J. J. Reed' }, { about: 'J. J. Reed' }] });

    // Her heirs are known alive only to 1923-01-27, so a death in 1925 cannot be worked out.
    expect(await send({ kind: 'what_if', person: rachel.id, died: ['1925-06-01', '1925-06-01'], asof: '1925-06-01' }))
      .toMatchObject({ kind: 'refused', code: 'survivorship_unclear' });

    // Without the day she was still alive, J. J. Reed's estate cannot tell whether she outlived him.
    expect(await send({ kind: 'what_if', person: rachel.id, died: null, asof: '1920-12-31' }))
      .toMatchObject({ kind: 'refused', code: 'survivorship_unclear' });

    // A range that ends before it starts is refused, and nothing changes.
    expect(await send({ kind: 'what_if', person: rachel.id, died: ['1925-06-01', '1924-06-01'], asof: '1925-06-01' }))
      .toMatchObject({ kind: 'refused', code: 'bad_date_range' });

    // The family's own graph still reads the export's owners.
    expect(await send({ kind: 'holdings', asof: '1920-12-31' }))
      .toMatchObject({ kind: 'holdings', rows: expectedHoldings(reed, '1920-12-31') });
  });
}, 20000);

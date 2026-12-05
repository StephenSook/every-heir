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

// Gigger v. White: the record works out the decedent's 1988 estate under the 1985 law, where her
// husband takes a child's part, 1/4 beside three children. Hypotheticals under other laws, not what
// happened.
const giggerSource = readFileSync(new URL('../../../data/export/gigger-v-white.json', import.meta.url), 'utf8');
const gigger = parseExport(giggerSource);

test('a what-if under another law works one death out under the era it names, on a copy', async () => {
  await withReplayWorker<WorkerRequest, WorkerResponse>(async (send) => {
    await send({ kind: 'init' });
    await send({ kind: 'load_family', export: giggerSource });
    expect(await send({ kind: 'replay' })).toMatchObject({ kind: 'replayed' });

    // The rule book's eras, in order, for the choice of law.
    const eras = await send({ kind: 'rule_eras' });
    if (eras.kind !== 'rule_eras') throw new Error(JSON.stringify(eras));
    expect(eras.eras.map(({ id }) => id)).toEqual(['ga-before-1863', 'ga-1863-widow-elects', 'ga-1968-gap',
      'ga-1969-widow-takes', 'ga-1982-ocga-53-4-2', 'ga-1985-ocga-53-4-2', 'ga-ocga-53-2-1', 'ga-ocga-53-2-1-2022']);
    expect(eras.eras[3]).toEqual({ id: 'ga-1969-widow-takes', title: "1969 to 1982: the widow takes a child's part with no election",
      from: '1969-07-01', to: '1982-11-01' });

    // Under the 1998 law a spouse takes a child's part but never less than a third: 1/3, and 2/9 to
    // each child. Every other fact stays as entered.
    // The record's own date for that estate, before the husband's 1994 death.
    const asof = '1988-12-31';
    const later = await send({ kind: 'what_if_era', person: 'gigger-decedent', era: 'ga-ocga-53-2-1', asof });
    if (later.kind !== 'what_if') throw new Error(JSON.stringify(later));
    expect(later.death).toMatchObject({ person: 'gigger-decedent', settled: true, era: 'ga-ocga-53-2-1' });
    expect(later.death!.shares.map(({ heir, num, den }) => `${heir} ${num}/${den}`)).toEqual([
      'gigger-husband 1/3', 'gigger-daughter-1 2/9', 'gigger-daughter-2 2/9', 'gigger-son 2/9']);
    expect(later.before.rows).toEqual(expectedHoldings(gigger, asof));
    expect(later.after.rows.map(({ owner, num, den }) => `${owner} ${num}/${den}`).sort()).toEqual([
      'gigger-daughter-1 2/9', 'gigger-daughter-2 2/9', 'gigger-husband 1/3', 'gigger-son 2/9']);
    expect(later.graph.after).toEqual(later.graph.before);

    // The era the record used gives the record's owners.
    const same = await send({ kind: 'what_if_era', person: 'gigger-decedent', era: 'ga-1985-ocga-53-4-2', asof });
    if (same.kind !== 'what_if') throw new Error(JSON.stringify(same));
    expect(same.after.rows).toEqual(same.before.rows);

    // The 1982 law gives a child's part to a widow only: her husband is not covered, so it refuses.
    expect(await send({ kind: 'what_if_era', person: 'gigger-decedent', era: 'ga-1982-ocga-53-4-2', asof }))
      .toMatchObject({ kind: 'refused', code: 'spouse_not_covered', reasons: [{ about: 'her husband (stepfather of her children)' }],
        detail: { death: 'gigger-decedent' } });
    // The 1968 gap and the law before 1863 are refused by name, and an id no era has is no_era.
    expect(await send({ kind: 'what_if_era', person: 'gigger-decedent', era: 'ga-1968-gap', asof }))
      .toMatchObject({ kind: 'refused', code: 'rule_date_disputed' });
    expect(await send({ kind: 'what_if_era', person: 'gigger-decedent', era: 'ga-before-1863', asof }))
      .toMatchObject({ kind: 'refused', code: 'unverified_era' });
    expect(await send({ kind: 'what_if_era', person: 'gigger-decedent', era: 'no-such-era', asof }))
      .toMatchObject({ kind: 'refused', code: 'no_era' });
    // Someone with no worked-out death has no estate to work out again.
    expect(await send({ kind: 'what_if_era', person: 'gigger-husband', era: 'ga-ocga-53-2-1', asof }))
      .toMatchObject({ kind: 'fatal', message: 'gigger-husband has no worked-out death.' });

    // The family's own graph still reads the export's owners.
    expect(await send({ kind: 'holdings', asof })).toMatchObject({ kind: 'holdings', rows: expectedHoldings(gigger, asof) });
  });
}, 20000);

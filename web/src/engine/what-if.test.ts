import { readFileSync } from 'node:fs';
import { expect, test } from 'vitest';
import { withReplayWorker } from '../../tests/fixtures/replay-worker';
import type { EditChange } from './edit-facts';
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
    // Elizabeth Norman Reed's 1902 death is not in the court record, so it stops on no code.
    expect(removed.stopped).toEqual([{ person: 'elizabeth-norman-reed', codes: [] }]);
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
    // widow only: the engine refuses rather than guess, in its own words, which name him.
    expect(await send({ kind: 'what_if', person: rachel.id, died: ['1897-06-01', '1897-06-01'], asof: '1920-12-31' }))
      .toMatchObject({ kind: 'refused', code: 'spouse_not_covered', reasons: [
        { reason: 'This rule era covers widows only; J. J. Reed is not recorded as one.', fix: "Check the spouse's sex in the record." },
        // A husband has no election under a widow-only rule, so the fix says none applies
        // (to_settle.NO_ELECTION_FIX) rather than send the user after one.
        { reason: "The record does not say whether J. J. Reed took dower or a child's part.",
          fix: "No election applies under this rule era, so adding one won't settle this death." },
      ] });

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

// Moving Rachel Norman Reed's death to 1900 makes her daughter Elizabeth, who died in 1902, one of
// her heirs. The record never listed Elizabeth's death, since there she died holding nothing. Edit
// family and What if both settle it in date order, so her share passes to her five children.
test('a recorded death an edit or what-if gives a share settles too', async () => {
  await withReplayWorker<WorkerRequest, WorkerResponse>(async (send) => {
    await send({ kind: 'init' });
    await send({ kind: 'load_family', export: source });
    expect(await send({ kind: 'replay' })).toMatchObject({ kind: 'replayed' });
    const died: [string, string] = ['1900-01-01', '1900-01-01'];
    const grandchildren = [1, 2, 3, 4, 5].map((n) => `grandchild-${n}`);
    const check = (rows: { owner: string; num: bigint; den: bigint; died_unsettled: boolean }[]) => {
      expect(rows.some(({ owner }) => owner === 'elizabeth-norman-reed')).toBe(false);
      expect(rows.filter(({ died_unsettled }) => died_unsettled)).toEqual([]);
      expect(grandchildren.map((id) => rows.find(({ owner }) => owner === id))
        .map((row) => row && `${row.num}/${row.den}`)).toEqual(Array(5).fill('1/40'));
    };

    const whatIf = await send({ kind: 'what_if', person: rachel.id, died, asof: '1920-12-31' });
    if (whatIf.kind !== 'what_if') throw new Error(JSON.stringify(whatIf));
    check(whatIf.after.rows);
    expect(whatIf.stopped).toEqual([]);

    const edited = await send({ kind: 'edit', changes: [{ kind: 'move_dates', id: rachel.id, died }], asof: '1920-12-31' });
    if (edited.kind !== 'edited') throw new Error(JSON.stringify(edited));
    expect(edited.deaths.map(({ person, settled }) => [person, settled])).toEqual([
      ['jj-reed', true], [rachel.id, true], ['elizabeth-norman-reed', true],
    ]);
    expect(edited.unsettled).toEqual([]);
    check(edited.snapshot.rows);

    // Gigger's husband held a share in the record, which lists no settlement of his 1994 death. A
    // what-if that gives him nothing new leaves it out, as the record does.
    await send({ kind: 'load_family', export: giggerSource });
    expect(await send({ kind: 'replay' })).toMatchObject({ kind: 'replayed' });
    const decedent = gigger.facts.people.find(({ id }) => id === 'gigger-decedent')!;
    const same = await send({ kind: 'what_if', person: decedent.id, died: [decedent.died_from!, decedent.died_to!],
      asof: '1990-12-11' });
    if (same.kind !== 'what_if') throw new Error(JSON.stringify(same));
    expect(same.stopped).toEqual([{ person: 'gigger-husband', codes: [] }]);

    // Still out after edits that moved his death before hers, where he holds nothing, and a what-if
    // that moves it back: the record decides, not an earlier edit. The child is a test fixture.
    const steps: EditChange[] = [
      { kind: 'add_person', id: 'gigger-husband-child', name: 'Child (test fixture)', born: ['1970-01-01', '1970-01-01'],
        alive_on: '2001-01-01' },
      { kind: 'add_child', child: 'gigger-husband-child', parent: 'gigger-husband', eligible: 'yes' },
      { kind: 'move_dates', id: 'gigger-husband', died: ['1987-01-01', '1987-01-01'] },
    ];
    for (const change of steps) {
      expect(await send({ kind: 'edit', changes: [change], asof: '2001-01-01' })).toMatchObject({ kind: 'edited' });
    }
    const back = await send({ kind: 'what_if', person: 'gigger-husband', died: ['1994-01-01', '1994-12-31'], asof: '2001-01-01' });
    if (back.kind !== 'what_if') throw new Error(JSON.stringify(back));
    expect(back.death).toMatchObject({ person: 'gigger-husband', settled: false });
    expect(back.after.rows.some(({ owner }) => owner === 'gigger-husband-child')).toBe(false);
  });
}, 60000);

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
      from: '1969-07-01', to: '1982-11-01', unused: null });
    // The refusal each era would give before settling a death, so the what-if can say which can't answer.
    expect(eras.eras.map(({ unused }) => unused)).toEqual(['unverified_era', null, 'rule_date_disputed', null, null, null, null, null]);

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
      .toMatchObject({ kind: 'refused', code: 'spouse_not_covered', reasons: [
        { reason: 'This rule era covers widows only; her husband (stepfather of her children) is not recorded as one.' }],
        detail: { death: 'gigger-decedent' } });
    // The 1968 gap and the law before 1863 are refused by name, and an id no era has is no_era.
    expect(await send({ kind: 'what_if_era', person: 'gigger-decedent', era: 'ga-1968-gap', asof }))
      .toMatchObject({ kind: 'refused', code: 'rule_date_disputed' });
    expect(await send({ kind: 'what_if_era', person: 'gigger-decedent', era: 'ga-before-1863', asof }))
      .toMatchObject({ kind: 'refused', code: 'unverified_era' });
    expect(await send({ kind: 'what_if_era', person: 'gigger-decedent', era: 'no-such-era', asof }))
      .toMatchObject({ kind: 'refused', code: 'no_era' });
    // Someone not entered, and someone with no death date, are refused as engine.py refuses them.
    expect(await send({ kind: 'what_if_era', person: 'nobody', era: 'ga-ocga-53-2-1', asof }))
      .toMatchObject({ kind: 'refused', code: 'unknown_person', reasons: [{ reason: 'Nobody has not been entered.' }] });
    expect(await send({ kind: 'what_if_era', person: 'gigger-son', era: 'ga-ocga-53-2-1', asof }))
      .toMatchObject({ kind: 'refused', code: 'no_death_date', reasons: [{ reason: "A son of the decedent (appellant) has no recorded date of death." }] });

    // The family's own graph still reads the export's owners.
    expect(await send({ kind: 'holdings', asof })).toMatchObject({ kind: 'holdings', rows: expectedHoldings(gigger, asof) });
  });
}, 20000);

// Jones v. Alexander: the record refuses the 1950 estate of Mollie Nunnally's daughter, because the
// law then gave a child's part to a widow only and her husband survived her. Under the 2022 law he
// takes a third. A hypothetical, not what happened.
test('a what-if under another law can work out a death the record refused for its law', async () => {
  const jonesSource = readFileSync(new URL('../../../data/export/jones-v-alexander.json', import.meta.url), 'utf8');
  await withReplayWorker<WorkerRequest, WorkerResponse>(async (send) => {
    await send({ kind: 'init' });
    await send({ kind: 'load_family', export: jonesSource });
    const replayed = await send({ kind: 'replay' });
    expect(replayed).toMatchObject({ kind: 'replayed', deaths: [{ person: 'mollie-nunnally', settled: true },
      { person: 'nunnally-daughter', settled: false, codes: ['spouse_not_covered', 'election_unknown'] }] });
    const asof = '1950-12-31';
    const reply = await send({ kind: 'what_if_era', person: 'nunnally-daughter', era: 'ga-ocga-53-2-1-2022', asof });
    if (reply.kind !== 'what_if') throw new Error(JSON.stringify(reply));
    expect(reply.death).toMatchObject({ person: 'nunnally-daughter', settled: true, era: 'ga-ocga-53-2-1-2022' });
    expect(reply.death!.shares.map(({ heir, num, den }) => `${heir} ${num}/${den}`).sort()).toEqual([
      'dillard-child-2 1/6', 'dillard-child-3 1/6', 'dillard-child-4 1/6', 'dillard-child-appellee 1/6',
      'nunnally-daughter-husband 1/3']);
    // In the record her third stays with her, its estate not worked out; in the what-if it passes on.
    const before = reply.before.rows.find(({ owner }) => owner === 'nunnally-daughter');
    expect(before).toMatchObject({ num: 1n, den: 3n, died_unsettled: true });
    expect(reply.after.rows.some(({ owner }) => owner === 'nunnally-daughter')).toBe(false);
    expect(reply.graph.after).toEqual(reply.graph.before);
    expect(reply.stopped).toEqual([]);
    // Moving her mother's death within its own range leaves the daughter's later death refused, and
    // the reply carries why, the codes the record's own replay stops on.
    const mollie = parseExport(jonesSource).facts.people.find(({ id }) => id === 'mollie-nunnally')!;
    const moved = await send({ kind: 'what_if', person: mollie.id, died: [mollie.died_from!, mollie.died_to!], asof });
    if (moved.kind !== 'what_if') throw new Error(JSON.stringify(moved));
    expect(moved.stopped).toEqual([{ person: 'nunnally-daughter', codes: ['spouse_not_covered', 'election_unknown'] }]);
    expect(moved.after.rows.find(({ owner }) => owner === 'nunnally-daughter')).toMatchObject({ died_unsettled: true });
    // The law in the record still refuses it, for its own reasons.
    expect(await send({ kind: 'what_if_era', person: 'nunnally-daughter', era: 'ga-1863-widow-elects', asof }))
      .toMatchObject({ kind: 'refused', code: 'spouse_not_covered' });
  });
}, 20000);

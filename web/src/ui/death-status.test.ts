import { readFileSync } from 'node:fs';
import { expect, test, vi } from 'vitest';
import { withReplayWorker } from '../../tests/fixtures/replay-worker';
import { connectWorker } from '../engine/client';
import type { FamilyExport } from '../engine/export-types';
import type { WorkerRequest, WorkerResponse } from '../engine/protocol';
import { queueRequests } from '../engine/queue';
import { parseExactJson } from '../engine/rational';
import { explainUnsettled, heldAtDeath, ownersByAsk, unsettledDeathWords, type HoldingsRead } from './death-status';

const source = (id: string) => readFileSync(new URL(`../../../data/export/${id}.json`, import.meta.url), 'utf8');
const court = (id: string) => parseExactJson(source(id)) as FamilyExport;

const nothing = 'Held no share when they died, so there was nothing to settle.';
const stoppedWords = "Stopped: the record can't settle this death. The land says why.";
const before = 'Held no share in this graph when they died. A death before theirs is stopped, and settling it could change that.';
const orderOpen = "Held no share in this graph when they died. The record doesn't show whether a stopped death came before theirs, and settling it could change that.";

// A settlement can still name an heir no land reaches: an edit that moves B's land away leaves B's
// settlement giving C a share of nothing (edit-settle.test.ts). Holdings traced from the first
// holder say C held nothing, and that is what counts, not the settlement.
test('whether a person held a share comes from the owners on their last day, not from settlements', async () => {
  const people = [
    { id: 'd', name: 'D', died_from: '1900-01-01', died_to: '1900-12-31' },
    { id: 'b', name: 'B', died_from: '1910-01-01', died_to: '1910-12-31' },
    { id: 'c', name: 'C', died_from: '1920-01-01', died_to: '1920-12-31' },
  ] as FamilyExport['facts']['people'];
  const deaths = [
    { person: 'd', settled: true, era: 'e', person_checked: true, codes: [], shares: [{ heir: 'e', num: '1', den: '1', quote_id: 'q' }] },
    { person: 'b', settled: true, era: 'e', person_checked: true, codes: [], shares: [{ heir: 'c', num: '1', den: '1', quote_id: 'q' }] },
  ] as FamilyExport['deaths'];
  const asked: string[] = [];
  const read = async (asof: string): Promise<HoldingsRead> => { asked.push(asof); return { rows: [{ owner: 'e' }], unclear: [] }; };
  expect(await heldAtDeath(people, deaths, ['c'], read)).toEqual(new Map([['c', false]]));
  expect(asked).toEqual(['1920-12-31']);
  expect(await explainUnsettled(people, deaths, ['c'], read)).toEqual(new Map([['c', nothing]]));
  // An owner on that day held a share when they died.
  expect(await explainUnsettled(people, deaths, ['c'], async () => ({ rows: [{ owner: 'c' }], unclear: [] })))
    .toEqual(new Map([['c', 'Held a share when they died. The estate is not worked out.']]));
  // A day whose owners the graph can't name, or a read that fails, says nothing rather than guess.
  expect(await explainUnsettled(people, deaths, ['c'], async () => ({ rows: [], unclear: ['b'] }))).toEqual(new Map());
  expect(await explainUnsettled(people, deaths, ['c'], async () => undefined)).toEqual(new Map());
  expect(await explainUnsettled(people, deaths, ['c'], () => Promise.reject(new Error('worker gone')))).toEqual(new Map());
});

// "Before" only when the stopped death's last possible day comes before the other's first.
test('a stopped death says "before" only when the dates put it first, and otherwise that the order is open', () => {
  const { facts, deaths } = court('payton-v-johnson');
  const held = new Map([['rena-payton', false], ['payton-jr', false]]);
  const words = unsettledDeathWords(facts.people, deaths, held);
  expect(words.get('james-payton-sr')).toBe(stoppedWords);
  // James Payton, Sr. died in 1941, Rena Payton in 1950: his death came first.
  expect(words.get('rena-payton')).toBe(before);
  // Edit Rena's death into his 1941 range, and neither is known to come first.
  const overlapping = facts.people.map((person) => person.id === 'rena-payton'
    ? { ...person, died_from: '1941-01-01', died_to: '1941-12-31' } : person);
  expect(unsettledDeathWords(overlapping, deaths, held).get('rena-payton')).toBe(orderOpen);
  // A death that ended before the stopped one began has nothing to wait on.
  const earlier = facts.people.map((person) => person.id === 'rena-payton'
    ? { ...person, died_from: '1930-01-01', died_to: '1930-12-31' } : person);
  expect(unsettledDeathWords(earlier, deaths, held).get('rena-payton')).toBe(nothing);
  // No holding read for a person: no words.
  expect(unsettledDeathWords(facts.people, deaths, new Map()).has('rena-payton')).toBe(false);
});

test('a death behind an earlier stopped one waits on it', () => {
  // The first generated family: the holder's 1982 death crosses two rule eras, so the spouse's 1996
  // death waits on it.
  const [vector] = (parseExactJson(readFileSync(new URL('../../../vectors/random.json', import.meta.url), 'utf8')) as { vectors: FamilyExport[] }).vectors;
  const words = unsettledDeathWords(vector.facts.people, vector.deaths, new Map([['c2', false]]));
  expect(words.get('a')).toBe(stoppedWords);
  expect(words.get('s')).toBe('Waits on a death before it that the record stops.');
  expect(words.get('c2')).toBe(nothing);
  // A death the replay never reached that may have come first, possible from October 1982 while the
  // stopped death spans all of 1982: the replay's order is not the order of the deaths.
  const overlapping = vector.facts.people.map((person) => person.id === 's'
    ? { ...person, died_from: '1982-10-01', died_to: '1983-03-01' } : person);
  expect(unsettledDeathWords(overlapping, vector.deaths, new Map()).get('s'))
    .toBe("Not reached: the replay stopped at a death the record can't settle and never got to this one.");
});

// The real holdings query on the replayed court families, and one edit that makes two death ranges
// overlap.
test('on the replayed graph, each court death reads as its holdings show', async () => {
  await withReplayWorker<WorkerRequest, WorkerResponse>(async (send) => {
    expect(await send({ kind: 'init' })).toMatchObject({ kind: 'ready' });
    async function explain(id: string, edit?: WorkerRequest) {
      expect(await send({ kind: 'load_family', export: source(id) })).toMatchObject({ kind: 'loaded' });
      let { facts } = court(id);
      const replayed = await send({ kind: 'replay' });
      if (replayed.kind !== 'replayed') throw new Error(`No replay for ${id}`);
      let { deaths } = replayed;
      if (edit) {
        const reply = await send(edit);
        if (reply.kind !== 'edited') throw new Error(`The edit did not commit: ${JSON.stringify(reply).slice(0, 300)}`);
        ({ facts, deaths } = reply);
      }
      const ids = facts.people.filter(({ died_from }) => died_from).map(({ id: person }) => person);
      const read = ownersByAsk(send, facts.tracts.map(({ id: tract }) => tract));
      // Read as Ask queries, the owners on each last day are the land's own holdings read's.
      for (const { died_from, died_to } of facts.people.filter(({ died_from: from }) => from)) {
        const asof = died_to ?? died_from!;
        const land = await send({ kind: 'holdings', asof });
        if (land.kind !== 'holdings') throw new Error(`No holdings on ${asof}`);
        expect(await read(asof), `${id} ${asof}`).toEqual({
          rows: land.rows.map(({ owner }) => ({ owner })), unclear: [...land.unclear].sort() });
      }
      return Object.fromEntries(await explainUnsettled(facts.people, deaths, ids, read));
    }
    // Elizabeth Norman Reed died in 1902, while her mother Rachel still held her share.
    expect(await explain('reed-v-norman')).toEqual({ 'elizabeth-norman-reed': nothing });
    // Her husband took 1/4 at her 1988 death, and the record lists no settlement of his 1994 death.
    expect(await explain('gigger-v-white')).toEqual({ 'gigger-husband': 'Held a share when they died. The estate is not worked out.' });
    expect(await explain('payton-v-johnson')).toEqual({ 'james-payton-sr': stoppedWords, 'rena-payton': before, 'payton-jr': before });
    const overlap = await explain('payton-v-johnson', { kind: 'edit', changes: [
      { kind: 'move_dates', id: 'rena-payton', died: ['1941-01-01', '1941-12-31'] },
    ] });
    expect(overlap['rena-payton']).toBe(orderOpen);
    expect(await explain('roach-v-roach')).toEqual({});
  });
}, 60000);

// The reads go as Ask queries, so they have Ask's time limit and its restart. One that hangs or
// stops the engine reads as unknown, and the land's next read, waiting in the same line, still answers.
test("a read that hangs or stops the engine says nothing, and the land's next read still answers", async () => {
  class FakeWorker {
    onmessage: ((event: MessageEvent<WorkerResponse>) => void) | null = null;
    onerror: (() => void) | null = null;
    onmessageerror: (() => void) | null = null;
    posted: WorkerRequest[] = [];
    constructor(private readonly ask: 'hang' | 'trap' | 'answer') {}
    postMessage(message: WorkerRequest) {
      this.posted.push(message);
      const reply = (data: WorkerResponse) => queueMicrotask(() => this.onmessage?.({ data } as MessageEvent<WorkerResponse>));
      if (message.kind === 'init') reply({ kind: 'ready', version: '1.5.0', wasmBytes: 1 } as WorkerResponse);
      else if (message.kind === 'ask_preset') reply({ kind: 'ask_preset', file: message.file, statement: `// ${message.file}` });
      else if (message.kind === 'holdings') reply({ kind: 'holdings', asof: message.asof, rows: [], unclear: [], paths: [], queryMs: 1 });
      else if (message.kind === 'ask' && this.ask === 'trap') reply({ kind: 'fatal', message: 'unreachable' } as WorkerResponse);
      else if (message.kind === 'ask' && this.ask === 'answer') reply({ kind: 'ask_result', columns: ['owner'], rows: [], cut: 0 });
    }
    terminate() {}
  }
  for (const failure of ['hang', 'trap'] as const) {
    const workers = [new FakeWorker(failure)];
    const restart = vi.fn(() => {
      workers.push(new FakeWorker('answer'));
      return workers.at(-1) as unknown as Worker;
    });
    const client = connectWorker(workers[0] as unknown as Worker, { restart, askTimeoutMs: 200 });
    const send = queueRequests((request) => client.send(request));
    expect(await send({ kind: 'init', wasm: new Uint8Array([1]).buffer })).toMatchObject({ kind: 'ready' });
    const people = [{ id: 'c', name: 'C', died_from: '1920-01-01', died_to: '1920-12-31' }] as FamilyExport['facts']['people'];
    const words = explainUnsettled(people, [], ['c'], ownersByAsk(send, ['land']));
    const land = send({ kind: 'holdings', asof: '1921-12-31' });
    expect(await words, failure).toEqual(new Map());
    expect(await land, failure).toMatchObject({ kind: 'holdings', asof: '1921-12-31' });
    expect(restart, failure).toHaveBeenCalledTimes(1);
    // The next read for the words goes through on the fresh worker.
    expect(await ownersByAsk(send, ['land'])('1920-12-31'), failure).toEqual({ rows: [], unclear: [] });
  }
});

// Once the result the words are for is replaced, or the page is left, no further read goes out.
test('no read goes out once the words are no longer wanted', async () => {
  const sent: WorkerRequest[] = [];
  const reading = new AbortController();
  const send = async (request: WorkerRequest): Promise<WorkerResponse> => {
    sent.push(request);
    if (request.kind === 'ask_preset') return { kind: 'ask_preset', file: request.file, statement: request.file };
    // The first query answers, and by then the result was replaced.
    reading.abort();
    return { kind: 'ask_result', columns: ['id'], rows: [], cut: 0 };
  };
  const people = [
    { id: 'b', name: 'B', died_from: '1910-01-01', died_to: '1910-12-31' },
    { id: 'c', name: 'C', died_from: '1920-01-01', died_to: '1920-12-31' },
  ] as FamilyExport['facts']['people'];
  expect(await explainUnsettled(people, [], ['b', 'c'], ownersByAsk(send, ['land', 'other'], reading.signal), reading.signal))
    .toEqual(new Map());
  expect(sent.filter(({ kind }) => kind === 'ask')).toHaveLength(1);
  // Aborted before it starts, it sends nothing at all.
  sent.length = 0;
  expect(await heldAtDeath(people, [], ['b', 'c'], ownersByAsk(send, ['land'], reading.signal), reading.signal)).toEqual(new Map());
  expect(sent).toEqual([]);
});

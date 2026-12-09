import { expect, test, vi } from 'vitest';
import { askStoppedMessages, connectWorker } from './client';
import type { WorkerRequest, WorkerResponse } from './protocol';
import { queueRequests } from './queue';

// A worker that answers at once, except a holdings read, which it answers when the test lets it, and
// the heavy query, which never returns.
class FakeWorker {
  onmessage: ((event: MessageEvent<WorkerResponse>) => void) | null = null;
  onerror: (() => void) | null = null;
  onmessageerror: (() => void) | null = null;
  posted: WorkerRequest[] = [];
  held: (() => void)[] = [];
  postMessage(message: WorkerRequest) {
    this.posted.push(message);
    const reply = (data: WorkerResponse) => queueMicrotask(() => this.onmessage?.({ data } as MessageEvent<WorkerResponse>));
    if (message.kind === 'init') reply({ kind: 'ready', version: '1.5.0', wasmBytes: 1 } as WorkerResponse);
    else if (message.kind === 'holdings') this.held.push(() => reply({ kind: 'holdings', asof: message.asof, rows: [], unclear: [], paths: [], queryMs: 1 }));
    else if (message.kind === 'ask' && message.statement !== heavy) reply({ kind: 'ask_result', columns: ['n'], rows: [{ n: message.statement }], cut: 0 });
    else if (message.kind !== 'ask') reply({ kind: `${message.kind}_done` } as unknown as WorkerResponse);
  }
  terminate() {}
}

const heavy = 'MATCH (a),(b),(c),(d),(e),(f),(g) RETURN count(*)';
const ask = (statement: string, id?: number): WorkerRequest => ({ kind: 'ask', statement, parameters: {}, ...id === undefined ? {} : { id } });

async function setUp() {
  const workers = [new FakeWorker()];
  const restart = vi.fn(() => {
    workers.push(new FakeWorker());
    return workers.at(-1) as unknown as Worker;
  });
  const client = connectWorker(workers[0] as unknown as Worker, { restart, askTimeoutMs: 1000 });
  await client.send({ kind: 'init', wasm: new Uint8Array([1]).buffer });
  return { send: queueRequests((request) => client.send(request)), workers, restart };
}

const asks = (worker: FakeWorker) => worker.posted.filter(({ kind }) => kind === 'ask').map((message) => (message as { statement: string }).statement);

test('Stop drops a run still waiting behind another read, and the worker never gets it', async () => {
  const { send, workers, restart } = await setUp();
  const read = send({ kind: 'holdings', asof: '1920-12-31' });
  const run = send(ask('RETURN 1', 1));
  expect(await send({ kind: 'ask_stop', id: 1 })).toEqual({ kind: 'ask_stopped' });
  // It answers at once, while the read it waited behind is still running.
  expect(await run).toEqual({ kind: 'ask_error', code: 'stopped', message: askStoppedMessages.stop });
  workers[0].held.shift()!();
  expect(await read).toMatchObject({ kind: 'holdings' });
  expect(asks(workers[0])).toEqual([]);
  expect(restart).not.toHaveBeenCalled();
  // The next run goes through.
  expect(await send(ask('RETURN 2', 2))).toMatchObject({ kind: 'ask_result', rows: [{ n: 'RETURN 2' }] });
});

test('Stop ends a run the worker has, and the graph is ready again', async () => {
  const { send, workers, restart } = await setUp();
  const run = send(ask(heavy, 3));
  await vi.waitFor(() => expect(asks(workers[0])).toEqual([heavy]));
  expect(await send({ kind: 'ask_stop', id: 3 })).toEqual({ kind: 'ask_stopped' });
  expect(await run).toEqual({ kind: 'ask_error', code: 'stopped', message: askStoppedMessages.stop });
  expect(restart).toHaveBeenCalledTimes(1);
  expect(await send(ask('RETURN 4', 4))).toMatchObject({ kind: 'ask_result' });
});

test("Stop leaves alone what it doesn't name: another run, and a run that already ended", async () => {
  const { send, workers, restart } = await setUp();
  // An unnamed query (the deaths question's holdings reads) runs, and a named run waits behind it.
  const unnamed = send(ask(heavy));
  const run = send(ask('RETURN 5', 5));
  await vi.waitFor(() => expect(asks(workers[0])).toEqual([heavy]));
  expect(await send({ kind: 'ask_stop', id: 5 })).toEqual({ kind: 'ask_stopped' });
  expect(await run).toEqual({ kind: 'ask_error', code: 'stopped', message: askStoppedMessages.stop });
  expect(restart).not.toHaveBeenCalled();
  // A Stop for a run that ended, or was never sent, does nothing to the query running now.
  expect(await send({ kind: 'ask_stop', id: 5 })).toEqual({ kind: 'ask_stopped' });
  expect(await send({ kind: 'ask_stop', id: 99 })).toEqual({ kind: 'ask_stopped' });
  expect(restart).not.toHaveBeenCalled();
  // The unnamed query keeps its own time limit.
  expect(await unnamed).toMatchObject({ kind: 'ask_error', code: 'stopped' });
  expect(restart).toHaveBeenCalledTimes(1);
});

test('requests go to the worker one at a time, in the order sent', async () => {
  const { send, workers } = await setUp();
  const first = send({ kind: 'holdings', asof: '1900-12-31' });
  const second = send(ask('RETURN 6', 6));
  await Promise.resolve();
  expect(workers[0].posted.map(({ kind }) => kind)).toEqual(['init', 'holdings']);
  workers[0].held.shift()!();
  await first;
  expect(await second).toMatchObject({ kind: 'ask_result' });
  expect(workers[0].posted.map(({ kind }) => kind)).toEqual(['init', 'holdings', 'ask']);
});

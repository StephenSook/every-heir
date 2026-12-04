import { afterEach, expect, test, vi } from 'vitest';
import { askStoppedMessages, connectWorker, engineStoppedMessage } from './client';
import type { WorkerRequest, WorkerResponse } from './protocol';

type Answer = (message: WorkerRequest) => WorkerResponse | undefined;

// A worker that answers each message with answer(message), or stays silent when it returns undefined.
class FakeWorker {
  onmessage: ((event: MessageEvent<WorkerResponse>) => void) | null = null;
  onerror: (() => void) | null = null;
  onmessageerror: (() => void) | null = null;
  posted: WorkerRequest[] = [];
  terminated = false;
  private readonly answer: Answer;
  constructor(answer: Answer) {
    this.answer = answer;
  }
  postMessage(message: WorkerRequest) {
    this.posted.push(message);
    const reply = this.answer(message);
    if (reply) queueMicrotask(() => this.onmessage?.({ data: reply } as MessageEvent<WorkerResponse>));
  }
  terminate() {
    this.terminated = true;
  }
}

const ready: WorkerResponse = { kind: 'ready', version: '1.5.0', wasmBytes: 1 } as WorkerResponse;
const ok = (kind: string) => ({ kind } as unknown as WorkerResponse);
const result: WorkerResponse = { kind: 'ask_result', columns: ['n'], rows: [{ n: 1 }], cut: 0 };
const heavy: WorkerRequest = { kind: 'ask', statement: 'MATCH (a),(b),(c),(d),(e),(f),(g) RETURN count(*)', parameters: {} };
const simple: WorkerRequest = { kind: 'ask', statement: 'MATCH (p:Person) RETURN count(p)', parameters: {} };

// Answers everything, except a heavy ask, which never returns.
const healthy: Answer = (message) => {
  if (message.kind === 'init') return ready;
  if (message.kind === 'ask') return message.statement === heavy.statement ? undefined : result;
  return ok(message.kind === 'load_family' ? 'loaded' : `${message.kind}_done`);
};

function setUp(first: Answer = healthy, later: Answer = healthy) {
  const workers: FakeWorker[] = [new FakeWorker(first)];
  const restart = vi.fn(() => {
    const next = new FakeWorker(later);
    workers.push(next);
    return next as unknown as Worker;
  });
  const engine = connectWorker(workers[0] as unknown as Worker, { restart, askTimeoutMs: 1000 });
  return { engine, workers, restart };
}

async function loadFamily(engine: ReturnType<typeof connectWorker>) {
  await engine.send({ kind: 'init', wasm: new Uint8Array([1, 2, 3]).buffer });
  await engine.send({ kind: 'load_family', export: '{}' });
  await engine.send({ kind: 'replay' });
  await engine.send({ kind: 'holdings', asof: '1920-12-31' });
  await engine.send({ kind: 'own_view', asof: '1920-12-31' });
  await engine.send({ kind: 'own_view', asof: '1920-12-31', commit: true });
}

afterEach(() => {
  vi.useRealTimers();
});

test('a query past the time limit restarts the worker, replays what changed state, and the next query runs', async () => {
  vi.useFakeTimers();
  const { engine, workers, restart } = setUp();
  await loadFamily(engine);
  const stopped = engine.send(heavy);
  await vi.advanceTimersByTimeAsync(1000);
  expect(await stopped).toEqual({ kind: 'ask_error', code: 'stopped', message: askStoppedMessages.timeout });
  expect(restart).toHaveBeenCalledTimes(1);
  expect(workers[0].terminated).toBe(true);
  // Only what changed state comes back, in order: no holdings read, no plain view, no ask.
  expect(workers[1].posted.map(({ kind }) => kind)).toEqual(['init', 'load_family', 'replay', 'own_view']);
  const init = workers[1].posted[0] as Extract<WorkerRequest, { kind: 'init' }>;
  expect(Array.from(new Uint8Array(init.wasm!))).toEqual([1, 2, 3]);
  expect(await engine.send(simple)).toEqual(result);
});

test('the time limit message names the limit in seconds', () => {
  expect(askStoppedMessages.timeout).toBe(
    'That query took longer than 8 seconds, so I stopped it. The graph is ready again.',
  );
});

test('a query that answers in time leaves the worker alone', async () => {
  vi.useFakeTimers();
  const { engine, restart } = setUp();
  await loadFamily(engine);
  expect(await engine.send(simple)).toEqual(result);
  await vi.advanceTimersByTimeAsync(5000);
  expect(restart).not.toHaveBeenCalled();
});

test('a query that stops the engine gets a fresh worker and says so', async () => {
  const crashing: Answer = (message) => message.kind === 'ask' && message.statement === heavy.statement
    ? { kind: 'fatal', message: engineStoppedMessage } : healthy(message);
  const { engine, restart } = setUp(crashing);
  await loadFamily(engine);
  expect(await engine.send(heavy)).toEqual({ kind: 'ask_error', code: 'stopped', message: askStoppedMessages.crashed });
  expect(restart).toHaveBeenCalledTimes(1);
  expect(await engine.send(simple)).toEqual(result);
});

test('Stop ends a running query and the graph is ready again', async () => {
  const { engine, restart } = setUp();
  await loadFamily(engine);
  const running = engine.send(heavy);
  expect(await engine.send({ kind: 'ask_stop' })).toEqual({ kind: 'ask_stopped' });
  expect(await running).toEqual({ kind: 'ask_error', code: 'stopped', message: askStoppedMessages.stop });
  expect(restart).toHaveBeenCalledTimes(1);
  expect(await engine.send(simple)).toEqual(result);
});

test('Stop with nothing running changes nothing', async () => {
  const { engine, restart } = setUp();
  await loadFamily(engine);
  expect(await engine.send({ kind: 'ask_stop' })).toEqual({ kind: 'ask_stopped' });
  expect(restart).not.toHaveBeenCalled();
});

test('when the restart cannot bring the graph back, the engine stays stopped', async () => {
  const broken: Answer = (message) => message.kind === 'init' ? { kind: 'fatal', message: engineStoppedMessage } : healthy(message);
  vi.useFakeTimers();
  const { engine } = setUp(healthy, broken);
  await loadFamily(engine);
  const stopped = engine.send(heavy);
  await vi.advanceTimersByTimeAsync(1000);
  expect(await stopped).toEqual({ kind: 'ask_error', code: 'stopped', message: engineStoppedMessage });
  await expect(engine.send(simple)).rejects.toThrow(engineStoppedMessage);
});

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

// A worker that refuses the second replay it is sent, the way the real worker refuses a family
// that cites a missing quote and keeps the graph it has.
const refusal = 'Missing rule or quote ga-1863-widow-elects/missing-quote.';
function refusingSecondReplay(reply: WorkerResponse = { kind: 'fatal', message: refusal }): Answer {
  let replays = 0;
  return (message) => message.kind === 'replay' && ++replays === 2 ? reply : healthy(message);
}

async function refuseAReplay(engine: ReturnType<typeof connectWorker>, expected: WorkerResponse) {
  await loadFamily(engine);
  expect(await engine.send({ kind: 'load_family', export: '{}' })).toEqual(ok('loaded'));
  expect(await engine.send({ kind: 'replay' })).toEqual(expected);
  expect(await engine.send({ kind: 'holdings', asof: '1920-12-31' })).toEqual(ok('holdings_done'));
}

test('a request the worker refused is refused again on restart, and the graph is ready', async () => {
  const { engine, restart, workers } = setUp(refusingSecondReplay(), refusingSecondReplay());
  await refuseAReplay(engine, { kind: 'fatal', message: refusal });
  const running = engine.send(heavy);
  expect(await engine.send({ kind: 'ask_stop' })).toEqual({ kind: 'ask_stopped' });
  expect(await running).toEqual({ kind: 'ask_error', code: 'stopped', message: askStoppedMessages.stop });
  expect(restart).toHaveBeenCalledTimes(1);
  // The restarted worker gets the refused replay too, so it ends up holding what the first one held.
  expect(workers[1].posted.filter(({ kind }) => kind === 'replay')).toHaveLength(2);
  expect(await engine.send(simple)).toEqual(result);
  expect(await engine.send({ kind: 'holdings', asof: '1920-12-31' })).toEqual(ok('holdings_done'));
});

test('a request refused the first time but taken on restart stops the engine', async () => {
  const { engine } = setUp(refusingSecondReplay(), healthy);
  await refuseAReplay(engine, { kind: 'fatal', message: refusal });
  const running = engine.send(heavy);
  await engine.send({ kind: 'ask_stop' });
  expect(await running).toEqual({ kind: 'ask_error', code: 'stopped', message: engineStoppedMessage });
  await expect(engine.send(simple)).rejects.toThrow(engineStoppedMessage);
});

test('a request the stopped engine answered stops recovery, even when a new worker would take it', async () => {
  // The first worker stops on the second replay and answers every later request with the stop
  // message, as the real worker does. Whether that replay changed it first is unknown.
  const trap: WorkerResponse = { kind: 'fatal', message: engineStoppedMessage };
  let replays = 0;
  let dead = false;
  const stopping: Answer = (message) => {
    if (dead) return trap;
    if (message.kind === 'replay' && ++replays === 2) {
      dead = true;
      return trap;
    }
    return healthy(message);
  };
  const { engine, workers, restart } = setUp(stopping, healthy);
  await loadFamily(engine);
  expect(await engine.send({ kind: 'load_family', export: '{}' })).toEqual(ok('loaded'));
  expect(await engine.send({ kind: 'replay' })).toEqual(trap);
  // The next query gets the stop message too, which starts a recovery.
  expect(await engine.send(simple)).toEqual({ kind: 'ask_error', code: 'stopped', message: engineStoppedMessage });
  expect(restart).toHaveBeenCalledTimes(1);
  expect(workers[1].posted.filter(({ kind }) => kind === 'replay')).toHaveLength(1);
  await expect(engine.send(simple)).rejects.toThrow(engineStoppedMessage);
});

const duplicate = {
  kind: 'refused', code: 'duplicate_person', reason: 'r', fix: 'f',
  reasons: [{ code: 'duplicate_person', reason: 'r', fix: 'f' }],
  detail: { message: 'm', death: null, codes: ['duplicate_person'] },
} as WorkerResponse;
const lateHeir: WorkerRequest = { kind: 'edit', asof: '1920-12-31', changes: [] };

test('an edit the worker refused with its reasons is refused again on restart, and the graph is ready', async () => {
  const refusing: Answer = (message) => message.kind === 'edit' ? duplicate : healthy(message);
  const { engine } = setUp(refusing, refusing);
  await loadFamily(engine);
  expect(await engine.send(lateHeir)).toEqual(duplicate);
  const running = engine.send(heavy);
  await engine.send({ kind: 'ask_stop' });
  expect(await running).toEqual({ kind: 'ask_error', code: 'stopped', message: askStoppedMessages.stop });
  expect(await engine.send(simple)).toEqual(result);
});

test('an edit refused with its reasons but taken on restart stops the engine', async () => {
  const refusing: Answer = (message) => message.kind === 'edit' ? duplicate : healthy(message);
  const { engine } = setUp(refusing, healthy);
  await loadFamily(engine);
  expect(await engine.send(lateHeir)).toEqual(duplicate);
  const running = engine.send(heavy);
  await engine.send({ kind: 'ask_stop' });
  expect(await running).toEqual({ kind: 'ask_error', code: 'stopped', message: engineStoppedMessage });
});

test('a restart replays each request as it was sent, even when the caller reuses the object', async () => {
  const { engine, workers } = setUp();
  await loadFamily(engine);
  const request = { kind: 'load_family', export: '{"family": "first"}' } as WorkerRequest & { export: string };
  await engine.send(request);
  request.export = '{"family": "second"}';
  await engine.send(request);
  const running = engine.send(heavy);
  await engine.send({ kind: 'ask_stop' });
  expect(await running).toEqual({ kind: 'ask_error', code: 'stopped', message: askStoppedMessages.stop });
  const loads = workers[1].posted.flatMap((message) => message.kind === 'load_family' ? [message.export] : []);
  expect(loads.slice(-2)).toEqual(['{"family": "first"}', '{"family": "second"}']);
});

const outOfRange = {
  ...duplicate, code: 'share_arithmetic_out_of_range',
  reasons: [{ code: 'share_arithmetic_out_of_range', reason: 'r', fix: 'f' }],
  detail: { message: 'm', death: null, codes: ['share_arithmetic_out_of_range'] },
} as WorkerResponse;

test('an edit refused for one reason and refused for another on restart stops the engine', async () => {
  const { engine } = setUp((message) => message.kind === 'edit' ? duplicate : healthy(message),
    (message) => message.kind === 'edit' ? outOfRange : healthy(message));
  await loadFamily(engine);
  expect(await engine.send(lateHeir)).toEqual(duplicate);
  const running = engine.send(heavy);
  await engine.send({ kind: 'ask_stop' });
  expect(await running).toEqual({ kind: 'ask_error', code: 'stopped', message: engineStoppedMessage });
});

test('an entry step taken the first time and refused on restart stops the engine', async () => {
  const step: WorkerRequest = { kind: 'own_call', step: { call: 'settle_all' } };
  const taken = { kind: 'own_step', outcome: { ok: true } } as WorkerResponse;
  const refused = { kind: 'own_step', outcome: { refused_codes: ['duplicate_person'] }, refusal: duplicate } as WorkerResponse;
  const { engine } = setUp((message) => message.kind === 'own_call' ? taken : healthy(message),
    (message) => message.kind === 'own_call' ? refused : healthy(message));
  await loadFamily(engine);
  expect(await engine.send(step)).toEqual(taken);
  const running = engine.send(heavy);
  await engine.send({ kind: 'ask_stop' });
  expect(await running).toEqual({ kind: 'ask_error', code: 'stopped', message: engineStoppedMessage });
});

test('a request is read once, so a field that changes reaches the worker and the log the same way', async () => {
  const { engine, workers } = setUp();
  await loadFamily(engine);
  let reads = 0;
  const view = { kind: 'own_view', asof: '1920-12-31', get commit() { reads += 1; return reads > 1; } } as unknown as WorkerRequest;
  await engine.send(view);
  const running = engine.send(heavy);
  await engine.send({ kind: 'ask_stop' });
  expect(await running).toEqual({ kind: 'ask_error', code: 'stopped', message: askStoppedMessages.stop });
  const commits = (worker: FakeWorker) => worker.posted.filter((message) => message.kind === 'own_view' && message.commit === true).length;
  expect(commits(workers[1])).toBe(commits(workers[0]));
});

test('a request sent while another is being copied is refused, and neither waits forever', async () => {
  const { engine } = setUp();
  await loadFamily(engine);
  let nested: Promise<WorkerResponse> | undefined;
  const load = { kind: 'load_family', get export() {
    nested ??= engine.send({ kind: 'holdings', asof: '1920-12-31' });
    return '{}';
  } } as unknown as WorkerRequest;
  await expect(engine.send(load)).rejects.toThrow('Wait for the current Relate request.');
  expect(await nested).toEqual(ok('holdings_done'));
});

import type { WorkerRequest, WorkerResponse } from './protocol';

// An Ask query that runs past this is stopped, and the worker is started again (measured
// 2026-12-04: an unbounded path count stopped the engine after about 5 s, and Firefox never
// answered within 10 s).
export const askTimeoutMs = 8000;
export const engineStoppedMessage = 'The engine stopped. Reload to start it again.';
export const askStoppedMessages = {
  timeout: `That query took longer than ${askTimeoutMs / 1000} seconds, so I stopped it. The graph is ready again.`,
  stop: 'You stopped that query. The graph is ready again.',
  crashed: 'That query stopped the engine, so I started it again. The graph is ready again.',
};
type StopReason = keyof typeof askStoppedMessages;
type Waiter = { resolve: (reply: WorkerResponse) => void; reject: (error: Error) => void };

// The requests that change what the worker holds. A restarted worker gets these again, in order,
// so the family, its edits and an entered family come back as they were. Reads are left out.
// Each one keeps what its first answer said about the worker: taken, or refused and why. The
// worker refuses a change and keeps what it has, so the restarted worker must answer each one the
// same way to end up holding the same graph.
function changesState(message: WorkerRequest): boolean {
  switch (message.kind) {
    case 'init':
    case 'load_family':
    case 'replay':
    case 'edit':
    case 'undo':
    case 'own_begin':
    case 'own_discard':
    case 'own_clear':
    case 'own_call':
      return true;
    case 'own_view':
      return message.commit === true;
    default:
      return false;
  }
}

// What an answer says about the worker's state: its kind, and for a refusal, why. Timings and
// snapshots are left out, since they differ between two runs of the same request.
function outcome(reply: WorkerResponse): string {
  switch (reply.kind) {
    case 'fatal': return `fatal:${reply.message}`;
    case 'refused': return `refused:${JSON.stringify(reply.detail.codes)}`;
    case 'own_step': return `own_step:${JSON.stringify([reply.outcome, reply.refusal?.detail.codes ?? null])}`;
    default: return reply.kind;
  }
}

// The engine bytes are moved to the worker, so the log keeps its own copy for a restart.
function copied(message: WorkerRequest): WorkerRequest {
  return message.kind === 'init' && message.wasm ? { ...message, wasm: message.wasm.slice(0) } : message;
}

export function connectWorker(first: Worker, options: { restart?: () => Worker; askTimeoutMs?: number } = {}) {
  const timeout = options.askTimeoutMs ?? askTimeoutMs;
  const log: { message: WorkerRequest; recorded?: string }[] = [];
  let worker = first;
  let waiting: Waiter | undefined;
  let ask: { answer: (reply: WorkerResponse) => void; timer: ReturnType<typeof setTimeout> } | undefined;
  let recovering = false;
  let stopped: Error | undefined;

  function wire(target: Worker) {
    target.onmessage = ({ data }: MessageEvent<WorkerResponse>) => {
      if (target !== worker) return;
      if (ask && !recovering && data.kind === 'fatal') {
        void recover('crashed');
        return;
      }
      if (ask && !recovering) {
        clearTimeout(ask.timer);
        ask = undefined;
      }
      const request = waiting;
      waiting = undefined;
      request?.resolve(data);
    };
    const broke = () => {
      if (target !== worker) return;
      if (ask && !recovering) {
        void recover('crashed');
        return;
      }
      fail(new Error('The Relate worker stopped.'));
    };
    target.onerror = broke;
    target.onmessageerror = broke;
  }

  function fail(error: Error) {
    stopped = error;
    waiting?.reject(error);
    waiting = undefined;
    worker.terminate();
  }

  function post(message: WorkerRequest): Promise<WorkerResponse> {
    return new Promise<WorkerResponse>((resolve, reject) => {
      waiting = { resolve, reject };
      try {
        worker.postMessage(message, message.kind === 'init' && message.wasm ? [message.wasm] : []);
      } catch (error) {
        waiting = undefined;
        reject(error);
      }
    });
  }

  // Ends the running query, starts a new worker and sends it every logged request. Only when
  // that fails does the engine stay stopped.
  async function recover(reason: StopReason) {
    if (!ask || recovering) return;
    const { answer, timer } = ask;
    clearTimeout(timer);
    ask = undefined;
    waiting = undefined;
    recovering = true;
    worker.onmessage = null;
    worker.onerror = null;
    worker.onmessageerror = null;
    worker.terminate();
    try {
      if (!options.restart) throw new Error(engineStoppedMessage);
      worker = options.restart();
      wire(worker);
      for (const { message, recorded } of log) {
        // A request the stopped engine answered may or may not have changed the worker before it
        // stopped, so no restart can know the graph it left.
        if (recorded === undefined || recorded === outcome({ kind: 'fatal', message: engineStoppedMessage })) {
          throw new Error(engineStoppedMessage);
        }
        const reply = await post(copied(message));
        // Each request must answer as it did the first time: taken again, or refused the same way.
        if (outcome(reply) !== recorded || (message.kind === 'init' && reply.kind !== 'ready')) {
          throw new Error(engineStoppedMessage);
        }
      }
      recovering = false;
      answer({ kind: 'ask_error', code: 'stopped', message: askStoppedMessages[reason] });
    } catch {
      recovering = false;
      fail(new Error(engineStoppedMessage));
      answer({ kind: 'ask_error', code: 'stopped', message: engineStoppedMessage });
    }
  }

  wire(first);
  return {
    close() {
      fail(new Error('The Relate worker stopped.'));
    },
    send(message: WorkerRequest): Promise<WorkerResponse> {
      // One copy, taken before anything reads the request. It picks the route, it is what the
      // worker gets and what a restart replays, so a request object that changes, or a getter
      // that sends while it is copied, can't make those differ.
      const request = structuredClone(message);
      if (request.kind === 'ask_stop') {
        if (ask && !recovering) void recover('stop');
        return Promise.resolve({ kind: 'ask_stopped' });
      }
      if (stopped) return Promise.reject(stopped);
      if (waiting || recovering) return Promise.reject(new Error('Wait for the current Relate request.'));
      if (request.kind !== 'ask') {
        if (!changesState(request)) return post(request);
        const entry: { message: WorkerRequest; recorded?: string } = { message: request };
        log.push(entry);
        return post(copied(request)).then((reply) => {
          entry.recorded = outcome(reply);
          return reply;
        });
      }
      return new Promise<WorkerResponse>((resolve, reject) => {
        ask = { answer: resolve, timer: setTimeout(() => void recover('timeout'), timeout) };
        post(request).then(resolve, reject);
      });
    },
  };
}

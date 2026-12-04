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

// The engine bytes are moved to the worker, so the log keeps its own copy for a restart.
function copied(message: WorkerRequest): WorkerRequest {
  return message.kind === 'init' && message.wasm ? { ...message, wasm: message.wasm.slice(0) } : message;
}

export function connectWorker(first: Worker, options: { restart?: () => Worker; askTimeoutMs?: number } = {}) {
  const timeout = options.askTimeoutMs ?? askTimeoutMs;
  const log: WorkerRequest[] = [];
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
      for (const message of log) {
        const reply = await post(copied(message));
        if (reply.kind === 'fatal' || (message.kind === 'init' && reply.kind !== 'ready')) {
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
      if (message.kind === 'ask_stop') {
        if (ask && !recovering) void recover('stop');
        return Promise.resolve({ kind: 'ask_stopped' });
      }
      if (stopped) return Promise.reject(stopped);
      if (waiting || recovering) return Promise.reject(new Error('Wait for the current Relate request.'));
      if (changesState(message)) log.push(copied(message));
      if (message.kind !== 'ask') return post(message);
      return new Promise<WorkerResponse>((resolve, reject) => {
        ask = { answer: resolve, timer: setTimeout(() => void recover('timeout'), timeout) };
        post(message).then(resolve, reject);
      });
    },
  };
}

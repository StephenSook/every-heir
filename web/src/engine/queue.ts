import { askStoppedMessages } from './client';
import type { WorkerRequest, WorkerResponse } from './protocol';

const stoppedReply: WorkerResponse = { kind: 'ask_error', code: 'stopped', message: askStoppedMessages.stop };

/** The page's one line to the worker: each request waits for the one before it, in the order sent.
 * An Ask run carries an id, and Stop names that id. A run still waiting its turn behind another
 * request (a land read, another query) answers "stopped" at once and never reaches the worker, and a
 * run the worker has is stopped there. Stop never waits in line, since the run it stops may be at the
 * head of it, and it never stops a request it doesn't name: a Stop for a run that already ended does
 * nothing. */
export function queueRequests(send: (request: WorkerRequest) => Promise<WorkerResponse>) {
  let pending: Promise<unknown> = Promise.resolve();
  // The Ask runs not yet answered, by id: waiting their turn, or with the worker.
  const runs = new Map<number, { started: boolean; stopped: boolean; stop: () => void }>();
  return (request: WorkerRequest): Promise<WorkerResponse> => {
    if (request.kind === 'ask_stop') {
      if (request.id === undefined) return send(request);
      const run = runs.get(request.id);
      if (!run) return Promise.resolve({ kind: 'ask_stopped' });
      if (run.started) return send(request);
      run.stop();
      return Promise.resolve({ kind: 'ask_stopped' });
    }
    const id = request.kind === 'ask' ? request.id : undefined;
    const run = id === undefined ? undefined : { started: false, stopped: false, stop: () => undefined };
    // Its turn: after the request before it, whatever that answered. A run stopped while waiting is
    // skipped, so the next request goes straight on.
    const turn = pending.then((): Promise<WorkerResponse> => {
      if (run?.stopped) return Promise.resolve(stoppedReply);
      if (run) run.started = true;
      return send(request);
    });
    pending = turn.catch(() => undefined);
    if (!run) return turn;
    runs.set(id!, run);
    const stopped = new Promise<WorkerResponse>((resolve) => {
      run.stop = () => {
        run.stopped = true;
        resolve(stoppedReply);
      };
    });
    return Promise.race([turn, stopped]).finally(() => runs.delete(id!));
  };
}

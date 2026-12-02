import type { WorkerRequest, WorkerResponse } from './protocol';

export function connectWorker(worker: Worker) {
  let pending: { resolve: (reply: WorkerResponse) => void; reject: (error: Error) => void } | undefined;
  let stopped: Error | undefined;
  worker.onmessage = ({ data }: MessageEvent<WorkerResponse>) => {
    const request = pending;
    pending = undefined;
    request?.resolve(data);
  };
  function stop() {
    stopped = new Error('The Relate worker stopped.');
    pending?.reject(stopped);
    pending = undefined;
    worker.terminate();
  }
  worker.onerror = stop;
  worker.onmessageerror = stop;
  return {
    close: stop,
    send(message: WorkerRequest) {
      if (stopped) return Promise.reject(stopped);
      if (pending) return Promise.reject(new Error('Wait for the current Relate request.'));
      return new Promise<WorkerResponse>((resolve, reject) => {
        pending = { resolve, reject };
        try {
          worker.postMessage(message, message.kind === 'init' && message.wasm ? [message.wasm] : []);
        } catch (error) {
          pending = undefined;
          reject(error);
        }
      });
    },
  };
}

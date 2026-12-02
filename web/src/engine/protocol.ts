export type WorkerRequest = { kind: 'init' };

export type WorkerResponse =
  | { kind: 'ready'; version: string; initMs: number }
  | {
      kind: 'refused';
      code: 'share_arithmetic_out_of_range';
      reason: string;
      fix: string;
      detail: { message: string };
    }
  | { kind: 'fatal'; message: string };

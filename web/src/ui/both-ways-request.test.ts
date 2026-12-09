import { readFileSync } from 'node:fs';
import { afterEach, expect, test, vi } from 'vitest';
import { originalHoldingsDate, type WorkerRequest, type WorkerResponse } from '../engine/protocol';
import { parseExport } from '../engine/verify';
import { Land } from './Land';

const effects: (() => void | (() => void))[] = [];
vi.mock('preact/hooks', async (importOriginal) => ({
  ...await importOriginal<typeof import('preact/hooks')>(),
  useCallback: (callback: unknown) => callback,
  useEffect: (effect: typeof effects[number]) => effects.push(effect),
  useLayoutEffect: () => {},
  useMemo: (read: () => unknown) => read(),
  useRef: (current: unknown) => ({ current }),
  useState: (initial: unknown) => [typeof initial === 'function' ? initial() : initial, () => {}],
}));

afterEach(() => {
  effects.length = 0;
  vi.unstubAllGlobals();
});

test("Payton's Land page sends Both answers at the date in the Python vector", () => {
  const family = parseExport(readFileSync(new URL('../../../data/export/payton-v-johnson.json', import.meta.url), 'utf8'));
  const { vectors } = JSON.parse(readFileSync(new URL('../../../vectors/both-ways.json', import.meta.url), 'utf8')) as {
    vectors: { family: string; death: string; as_of: string }[];
  };
  const vector = vectors.find((row) => row.family === family.family_id)!;
  vi.stubGlobal('matchMedia', () => ({ matches: false }));
  vi.stubGlobal('document', { querySelector: () => null });
  vi.stubGlobal('location', { hash: '#/?family=payton-v-johnson' });
  const send = vi.fn(async (request: WorkerRequest): Promise<WorkerResponse> => {
    if (request.kind !== 'both_ways') throw new Error(`Unexpected request: ${request.kind}`);
    return { ...request, ways: null };
  });
  Land({ family, send, onRead: () => {}, onError: () => {}, hidden: false, routeFamilyId: family.family_id,
    initial: { kind: 'holdings', asof: originalHoldingsDate, rows: [], paths: [], unclear: [], queryMs: 0 } });
  const cleanups = effects.map((effect) => effect());
  try {
    expect(send.mock.calls).toEqual([[{ kind: 'both_ways', person: vector.death, asof: vector.as_of }]]);
  } finally {
    cleanups.forEach((cleanup) => cleanup?.());
  }
});

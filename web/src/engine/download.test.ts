import { afterEach, expect, test, vi } from 'vitest';
import { fetchCounted } from './verify';

// Serves the body in the given chunks, so the counter is checked before the body ends.
function serve(chunks: number[]) {
  const pulled: number[] = [];
  vi.stubGlobal('fetch', vi.fn(async () => new Response(new ReadableStream<Uint8Array>({
    pull(controller) {
      const size = chunks[pulled.length];
      if (size === undefined) return controller.close();
      pulled.push(size);
      controller.enqueue(new Uint8Array(size).fill(pulled.length));
    },
  }, { highWaterMark: 0 }))));
  return pulled;
}

afterEach(() => vi.unstubAllGlobals());

test('the engine download counts each chunk as it arrives', async () => {
  const pulled = serve([3, 4, 5]);
  const seen: [number, number][] = [];
  const bytes = new Uint8Array(await fetchCounted('engine.wasm', 'https://example.test/', 12,
    (received) => seen.push([received, pulled.length])));
  // Each count lands while later chunks are still unread.
  expect(seen).toEqual([[3, 1], [7, 2], [12, 3]]);
  expect([...bytes]).toEqual([1, 1, 1, 2, 2, 2, 2, 3, 3, 3, 3, 3]);
});

test('a download longer than the receipt stops at the first extra chunk', async () => {
  const pulled = serve([6, 6, 6]);
  await expect(fetchCounted('engine.wasm', 'https://example.test/', 10, () => undefined))
    .rejects.toThrow('engine.wasm is longer than the build receipt says.');
  expect(pulled).toEqual([6, 6]);
});

test('a download shorter than the receipt is refused', async () => {
  serve([4]);
  await expect(fetchCounted('engine.wasm', 'https://example.test/', 10, () => undefined))
    .rejects.toThrow('engine.wasm is shorter than the build receipt says.');
});

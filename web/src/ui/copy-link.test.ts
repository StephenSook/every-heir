import { expect, test } from 'vitest';
import { linkCopier } from './copy-link';

// A promise this test settles by hand, so it can choose which copy finishes building first.
function later<T>() {
  let settle!: (value: T) => void;
  const promise = new Promise<T>((resolve) => { settle = resolve; });
  return { promise, settle };
}

test('an earlier copy that finishes building last never overwrites a newer one', async () => {
  const written: string[] = [];
  const copier = linkCopier(async (text) => { written.push(text); });
  const slow = later<string>();
  const first = copier.copy(() => slow.promise);
  const second = copier.copy(async () => 'newer link');
  expect(await second).toEqual({ kind: 'written', text: 'newer link' });
  slow.settle('older link');
  expect(await first).toEqual({ kind: 'stale' });
  expect(written).toEqual(['newer link']);
});

test('an edit, a new date or a closed panel drops a copy still on its way', async () => {
  const written: string[] = [];
  const copier = linkCopier(async (text) => { written.push(text); });
  const building = later<string>();
  const copy = copier.copy(() => building.promise);
  copier.cancel();
  building.settle('link before the edit');
  expect(await copy).toEqual({ kind: 'stale' });
  expect(written).toEqual([]);
});

test('writes run one at a time, so the newest press is the last write', async () => {
  const written: string[] = [];
  const firstWrite = later<void>();
  let calls = 0;
  const copier = linkCopier(async (text) => {
    calls++;
    if (calls === 1) await firstWrite.promise;
    written.push(text);
  });
  const first = copier.copy(async () => 'first link');
  // Let the first write start before the second press.
  await Promise.resolve();
  await Promise.resolve();
  const second = copier.copy(async () => 'second link');
  await Promise.resolve();
  expect(calls).toBe(1);
  firstWrite.settle();
  expect(await first).toEqual({ kind: 'stale' });
  expect(await second).toEqual({ kind: 'written', text: 'second link' });
  expect(written).toEqual(['first link', 'second link']);
});

test('a refused clipboard hands back the text, and a build error reaches the newest press only', async () => {
  const copier = linkCopier(async () => { throw new Error('Clipboard refused.'); });
  expect(await copier.copy(async () => 'a link')).toEqual({ kind: 'refused', text: 'a link' });
  await expect(copier.copy(async () => { throw new Error('Too long.'); })).rejects.toThrow('Too long.');
  const failing = later<string>();
  const stale = copier.copy(() => failing.promise.then(() => { throw new Error('Too long.'); }));
  copier.cancel();
  failing.settle('');
  expect(await stale).toEqual({ kind: 'stale' });
});

test('a refusal from an older write that comes back late offers nothing to copy by hand', async () => {
  const firstWrite = later<void>();
  let calls = 0;
  const copier = linkCopier(async () => {
    calls++;
    if (calls === 1) {
      await firstWrite.promise;
      throw new Error('Clipboard refused.');
    }
  });
  const first = copier.copy(async () => 'older link');
  await Promise.resolve();
  await Promise.resolve();
  expect(calls).toBe(1);
  const second = copier.copy(async () => 'newer link');
  firstWrite.settle();
  expect(await first).toEqual({ kind: 'stale' });
  expect(await second).toEqual({ kind: 'written', text: 'newer link' });
});

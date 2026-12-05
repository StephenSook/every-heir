import type { FamilyExport } from './export-types.ts';
import { parseExactJson, parseShare } from './rational.ts';

type ExpectedRow = FamilyExport['expected'][string][number];
export type Holding = Omit<ExpectedRow, 'num' | 'den'> & ReturnType<typeof parseShare>;

export function parseExport(text: string): FamilyExport {
  return parseExactJson(text) as FamilyExport;
}

export function expectedHoldings(family: FamilyExport, asof: string): Holding[] {
  return family.expected[asof].map((row) => ({ ...row, ...parseShare(row) }));
}

export function holdingsMatch(actual: Holding[], expected: Holding[]): boolean {
  return actual.length === expected.length && actual.every((row, index) => {
    const other = expected[index];
    return row.tract === other.tract && row.owner === other.owner
      && row.num === other.num && row.den === other.den && row.paths === other.paths
      && row.died_unsettled === other.died_unsettled;
  });
}

// The settlements a replay read back from the graph against those the export records: the same
// deaths, each settled the same way under the same rule era, with the same shares to the same heirs
// on the same quoted lines, in the same order.
export function recordedDeathsMatch(replayed: FamilyExport['deaths'], recorded: FamilyExport['deaths']): boolean {
  return replayed.length === recorded.length && replayed.every((death, index) => {
    const other = recorded[index];
    return death.person === other.person && death.settled === other.settled && death.era === other.era
      && death.shares.length === other.shares.length && death.shares.every((share, at) => {
        const { heir, num, den, quote_id } = other.shares[at];
        return share.heir === heir && share.num === num && share.den === den && share.quote_id === quote_id;
      });
  });
}

export type BuildReceipt = {
  build_sha: string;
  relate_version: string;
  // bytes: the engine's size, so the loader can show the download before the engine starts.
  engine_wasm: { path: string; sha256: string; bytes: number };
  exports: Record<string, string>;
};

export const reedFamilyId = 'reed-v-norman';

async function fetchBytes(path: string, base: string, signal?: AbortSignal): Promise<ArrayBuffer> {
  const response = await fetch(new URL(path, base), { redirect: 'error', signal });
  if (!response.ok) throw new Error(`${path} returned HTTP ${response.status}.`);
  return response.arrayBuffer();
}

// Reads the body chunk by chunk into one buffer of the size the build receipt names, and reports the
// bytes received so far. The download never holds two copies, and a body longer than the receipt
// stops at its first extra chunk. A browser without a readable body stream reads it in one piece.
export async function fetchCounted(path: string, base: string, total: number,
  progress: (received: number) => void, signal?: AbortSignal): Promise<ArrayBuffer> {
  const response = await fetch(new URL(path, base), { redirect: 'error', signal });
  if (!response.ok) throw new Error(`${path} returned HTTP ${response.status}.`);
  const reader = response.body?.getReader();
  if (!reader) return response.arrayBuffer();
  const bytes = new Uint8Array(total);
  let received = 0;
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    if (received + value.byteLength > total) {
      void reader.cancel();
      throw new Error(`${path} is longer than the build receipt says.`);
    }
    bytes.set(value, received);
    received += value.byteLength;
    progress(received);
  }
  if (received !== total) throw new Error(`${path} is shorter than the build receipt says.`);
  return bytes.buffer;
}

async function checkBytes(path: string, digest: string, base: string,
  read: () => Promise<ArrayBuffer> = () => fetchBytes(path, base)): Promise<ArrayBuffer> {
  if (!/^[a-f0-9]{64}$/.test(digest)) throw new Error(`No valid SHA-256 for ${path}.`);
  const bytes = await read();
  if (await sha256Hex(bytes) !== digest) throw new Error(`${path} did not match its build hash.`);
  return bytes;
}

export async function sha256Hex(bytes: BufferSource): Promise<string> {
  const hash = new Uint8Array(await crypto.subtle.digest('SHA-256', bytes));
  return Array.from(hash, (byte) => byte.toString(16).padStart(2, '0')).join('');
}

export type EngineDownload = (received: number, total: number) => void;

// signal stops every download, for a page that has moved on to another family.
export async function verifiedAssets(base: string, buildSha: string, familyId: string, download?: EngineDownload,
  signal?: AbortSignal) {
  const decoder = new TextDecoder('utf-8', { fatal: true });
  const receipt = parseExactJson(decoder.decode(await fetchBytes('build.json', base, signal))) as BuildReceipt;
  if (!/^[a-f0-9]{40}$/.test(buildSha) || receipt.build_sha !== buildSha) throw new Error('Build SHA mismatch.');
  const exportPath = `exports/${familyId}.json`;
  if (!/^[a-z0-9-]+$/.test(familyId) || !Object.hasOwn(receipt.exports, exportPath)) return;
  const enginePath = receipt.engine_wasm.path;
  if (!/^assets\/relate_bg-[\w-]+\.wasm$/.test(enginePath)) {
    throw new Error('Invalid Relate WASM path.');
  }
  // parseExactJson reads every JSON integer as a bigint.
  const size: unknown = receipt.engine_wasm.bytes;
  const total = typeof size === 'bigint' && size > 0n && size <= BigInt(Number.MAX_SAFE_INTEGER) ? Number(size) : 0;
  if (!total) throw new Error('Invalid Relate WASM size.');
  // When one download fails, or the page moves on, the other one stops too.
  const both = new AbortController();
  const stop = () => both.abort();
  signal?.addEventListener('abort', stop, { once: true });
  if (signal?.aborted) both.abort();
  download?.(0, total);
  let exportBytes: ArrayBuffer;
  let wasm: ArrayBuffer;
  try {
    [exportBytes, wasm] = await Promise.all([
      checkBytes(exportPath, receipt.exports[exportPath], base, () => fetchBytes(exportPath, base, both.signal)),
      checkBytes(enginePath, receipt.engine_wasm.sha256, base,
        () => fetchCounted(enginePath, base, total, (received) => download?.(received, total), both.signal)),
    ]);
  } catch (error) {
    both.abort();
    throw error;
  } finally {
    signal?.removeEventListener('abort', stop);
  }
  if (wasm.byteLength !== total) throw new Error('Relate WASM size did not match the build receipt.');
  const source = decoder.decode(exportBytes);
  const family = parseExport(source);
  if (family.family_id !== familyId || family.relate_version !== receipt.relate_version) {
    throw new Error('Family export identity or Relate version mismatch.');
  }
  // The digest the receipt names for this export, checked above, so the worksheet can name the file.
  return { family, source, wasm, sha256: receipt.exports[exportPath] };
}

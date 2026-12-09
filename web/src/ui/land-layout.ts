import { gcd } from '../engine/rational';
import type { Holding } from '../engine/verify';

type Slice = { row: Holding; weight: bigint };
type Tail = { kind: 'tail'; weight: bigint; members: Slice[]; waiting: boolean };
export type LandSegment =
  | ({ kind: 'owner' } & Slice)
  | Tail
  | { kind: 'unrecorded'; weight: bigint };

const ownerPatterns = ['0', '1', '2'] as const;
// waiting: a share held by an estate the record stopped at, or one that waits on it (LandBar's waitingOn).
export type LandPattern = typeof ownerPatterns[number] | 'tail' | 'unrecorded' | 'waiting';

export function landPattern(segment: LandSegment, index: number): LandPattern {
  if (segment.kind === 'tail' && segment.waiting) return 'waiting';
  return segment.kind === 'owner' ? ownerPatterns[index % ownerPatterns.length] : segment.kind;
}

export function segmentRows(segment: LandSegment): Holding[] {
  if (segment.kind === 'owner') return [segment.row];
  return segment.kind === 'tail' ? segment.members.map(({ row }) => row) : [];
}

export function scaleLandWeight(weight: bigint, denominator: bigint, width: number) {
  return Number(weight * 1_000_000_000n / denominator) * width / 1_000_000_000;
}

export function orderLandRows(rows: Holding[]) {
  return [...rows].sort((a, b) => {
    const delta = b.num * a.den - a.num * b.den;
    return delta < 0n ? -1 : delta > 0n ? 1 : 0;
  });
}

export function layoutLandBar(rows: Holding[], width: number, waitingOn?: ReadonlyMap<string, string>) {
  const denominator = rows.reduce((lcd, { den }) => lcd / gcd(lcd, den) * den, 1n);
  const segments: LandSegment[] = [];
  const tail: Tail = { kind: 'tail', weight: 0n, members: [], waiting: false };
  const waitingTail: Tail = { kind: 'tail', weight: 0n, members: [], waiting: true };
  // Convert the measured width to units of 1/1024 CSS pixel, then compare without rounding shares.
  const widthUnits = BigInt(Math.round(width * 1024));
  let unrecorded = denominator;
  for (const row of rows) {
    const weight = row.num * (denominator / row.den);
    unrecorded -= weight;
    if (widthUnits > 0n && weight * widthUnits < 3072n * denominator) {
      const group = waitingOn?.has(row.owner) ? waitingTail : tail;
      group.members.push({ row, weight });
      group.weight += weight;
    } else {
      segments.push({ kind: 'owner', row, weight });
    }
  }
  if (tail.members.length) segments.push(tail);
  if (waitingTail.members.length) segments.push(waitingTail);
  if (unrecorded > 0n) segments.push({ kind: 'unrecorded', weight: unrecorded });
  if (unrecorded < 0n) throw new Error('Holdings cover more than the tract.');
  return { denominator, segments };
}

type LabelRun = { start: number; end: number; rows: Holding[] };
type LabelDraft = LabelRun & { text: string; size: number; folded: boolean };

// newHeir: an heir just added. A segment too narrow for their name says "New" before the share, or
// "New" alone, so it doesn't read as the same bare share as its neighbour.
export function planLandLabels({ denominator, segments }: ReturnType<typeof layoutLandBar>,
  names: ReadonlyMap<string, string>, width: number, measure: (text: string) => number, newHeir?: string) {
  if (width <= 0) return [];
  const sizeOf = (text: string) => Math.ceil(measure(text)) + 8;
  const fraction = ({ num, den }: Holding) => `${num}/${den}`;
  const drafts: LabelDraft[] = [];
  let narrow: LabelRun | undefined;
  let offset = 0n;

  function fold(run: LabelRun): LabelDraft {
    const [first] = run.rows;
    const count = run.rows.length;
    const countText = `${count} small ${count === 1 ? 'share' : 'shares'}`;
    const equal = run.rows.every(({ num, den }) => num * first.den === first.num * den);
    let text = equal ? (count === 1 ? fraction(first) : `${count} × ${fraction(first)}`) : countText;
    if (sizeOf(text) > width) text = countText;
    return { ...run, text, size: sizeOf(text), folded: true };
  }

  for (const segment of segments) {
    const start = scaleLandWeight(offset, denominator, width);
    offset += segment.weight;
    const end = scaleLandWeight(offset, denominator, width);
    if (segment.kind === 'unrecorded') continue;
    const rows = segmentRows(segment);
    if (segment.kind === 'owner') {
      const { row } = segment;
      const share = fraction(row);
      const full = `${names.get(row.owner) ?? row.owner} ${share}`;
      const text = [full, ...row.owner === newHeir ? [`New ${share}`, 'New'] : []].find((label) => sizeOf(label) <= end - start) ?? share;
      const size = sizeOf(text);
      if (size <= end - start) {
        if (narrow) drafts.push(fold(narrow));
        narrow = undefined;
        drafts.push({ start, end, rows, text, size, folded: false });
        continue;
      }
    }
    narrow ??= { start, end, rows: [] };
    narrow.end = end;
    for (const row of rows) narrow.rows.push(row);
  }
  if (narrow) drafts.push(fold(narrow));

  let remaining = drafts.reduce((sum, { size }) => sum + size, 0);
  // A crowded rail can borrow room from the next segment or fold more neighbours.
  while (remaining > width && drafts.length > 1) {
    const last = drafts.pop()!;
    const before = drafts.pop()!;
    const merged = fold({ start: before.start, end: last.end, rows: [...before.rows, ...last.rows] });
    drafts.push(merged);
    remaining += merged.size - last.size - before.size;
  }
  if (remaining > width) return [];

  let right = 0;
  return drafts.map(({ start, end, rows, text, size, folded }) => {
    const left = Math.max(right, Math.min((start + end - size) / 2, width - remaining));
    right = left + size;
    remaining -= size;
    // Each owner's full name and share, for a hover title where the bar shows less.
    const full = rows.map((row) => `${names.get(row.owner) ?? row.owner} ${fraction(row)}`).join(', ');
    return { start, end, left, right, text, folded, full, owners: rows.map(({ owner }) => owner) };
  });
}

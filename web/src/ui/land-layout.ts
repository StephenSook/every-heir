import type { Holding } from '../engine/verify';

type Slice = { row: Holding; weight: bigint };
export type LandSegment =
  | ({ kind: 'owner' } & Slice)
  | { kind: 'tail'; weight: bigint; members: Slice[] }
  | { kind: 'unrecorded'; weight: bigint };

function gcd(a: bigint, b: bigint): bigint {
  while (b) [a, b] = [b, a % b];
  return a;
}

export function layoutLandBar(rows: Holding[], width: number) {
  const denominator = rows.reduce((lcd, { den }) => lcd / gcd(lcd, den) * den, 1n);
  const segments: LandSegment[] = [];
  const members: Slice[] = [];
  // Convert the measured width to units of 1/1024 CSS pixel, then compare without rounding shares.
  const widthUnits = BigInt(Math.round(width * 1024));
  let unrecorded = denominator;
  let tailWeight = 0n;
  for (const row of rows) {
    const weight = row.num * (denominator / row.den);
    unrecorded -= weight;
    if (widthUnits > 0n && weight * widthUnits < 3072n * denominator) {
      members.push({ row, weight });
      tailWeight += weight;
    } else {
      segments.push({ kind: 'owner', row, weight });
    }
  }
  if (members.length) segments.push({ kind: 'tail', weight: tailWeight, members });
  if (unrecorded > 0n) segments.push({ kind: 'unrecorded', weight: unrecorded });
  if (unrecorded < 0n) throw new Error('Holdings cover more than the tract.');
  return { denominator, segments };
}

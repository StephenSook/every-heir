const decimalInteger = /^-?[0-9]+$/;
const jsonInteger = /^-?(?:0|[1-9][0-9]*)$/;

export type Share = { num: bigint; den: bigint };

export function gcd(a: bigint, b: bigint): bigint {
  while (b) [a, b] = [b, a % b];
  return a;
}

export function reducedShare(num: bigint, den: bigint): Share {
  const divisor = gcd(num, den);
  return { num: num / divisor, den: den / divisor };
}

function sharePart(value: unknown, name: string): bigint {
  if (typeof value !== 'string' || !decimalInteger.test(value)) {
    throw new TypeError(`The share ${name} must be a base-10 integer string.`);
  }
  return BigInt(value);
}

export function parseShare({ num, den }: { num: unknown; den: unknown }) {
  const numerator = sharePart(num, 'numerator');
  const denominator = sharePart(den, 'denominator');
  if (denominator <= 0n) throw new RangeError('The share denominator must be positive.');
  return { num: numerator, den: denominator };
}

export function parseExactJson(text: string): unknown {
  return JSON.parse(text, (_key: string, value: unknown, context?: { source?: string }) => {
    if (typeof value !== 'number') return value;
    const source = context?.source;
    if (source !== undefined && jsonInteger.test(source)) return BigInt(source);
    if (!Number.isFinite(value)) throw new RangeError('JSON number out of range.');
    if (source !== undefined || !Number.isInteger(value)) return value;
    if (!Number.isSafeInteger(value)) throw new RangeError('Unsafe JSON integer without source text.');
    return BigInt(value);
  });
}

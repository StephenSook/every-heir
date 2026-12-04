import { expect, test } from 'vitest';
import { query } from './graph';
import { DataError, isWasmTrap } from './trap';

test("an error about the family's data is never a trap, whatever words its ids carry", () => {
  expect(isWasmTrap(new DataError('Missing rule or quote ga-1863-widow-elects/unreachable.'))).toBe(false);
  expect(isWasmTrap(new DataError('Missing death range for maximum-call-stack-size-exceeded.'))).toBe(false);
});

test('a real trap still counts, whether it arrives as a RuntimeError or as a plain Error with its words', () => {
  expect(isWasmTrap(new WebAssembly.RuntimeError('unreachable'))).toBe(true);
  expect(isWasmTrap(new Error('unreachable'))).toBe(true);
  expect(isWasmTrap(new Error('Missing rule or quote x/y.'))).toBe(false);
});

test("an error Relate returns for a query is the data's, not a trap", () => {
  const db = { execute: () => JSON.stringify({ rows: [], error: 'Variable `unreachable` not defined' }) };
  expect(() => query(db as never, 'engine_version')).toThrow(DataError);
});

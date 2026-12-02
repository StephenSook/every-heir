import { expect, test, vi } from 'vitest';
import { parseExactJson, parseShare } from './rational';

test('keeps_19_digit_denominators', () => {
  expect(parseShare({ num: '1', den: '9223372036854775807' }).den).toBe(9223372036854775807n);
});

test('parses_num_and_den_from_strings', () => {
  expect(parseShare({ num: '9007199254740993', den: '9007199254740997' })).toEqual({
    num: 9007199254740993n,
    den: 9007199254740997n,
  });
  expect(() => parseShare({ num: 1, den: '2' })).toThrow(TypeError);
  expect(() => parseShare({ num: '1', den: '0' })).toThrow(RangeError);
});

test('reads_integer_columns_from_source_text', () => {
  // Test fixture: the Relate JSON wire shape with signed 64-bit integers.
  const raw = '{"columnTypes":["INTEGER","INTEGER","FLOAT"],"rows":[{"a":9007199254740993,"b":-9223372036854775808,"c":1.0}]}';
  expect(parseExactJson(raw)).toEqual({
    columnTypes: ['INTEGER', 'INTEGER', 'FLOAT'],
    rows: [{ a: 9007199254740993n, b: -9223372036854775808n, c: 1 }],
  });
});

test('refuses_an_unsafe_integer_with_no_source_text', () => {
  const nativeParse = JSON.parse;
  const withoutSource = vi.spyOn(JSON, 'parse').mockImplementation((raw, reviver) =>
    nativeParse(raw, reviver && function (this: unknown, key, value) {
      return Reflect.apply(reviver, this, [key, value]);
    }),
  );
  try {
    expect(parseExactJson('{"safe":42}')).toEqual({ safe: 42n });
    expect(() => parseExactJson('{"unsafe":9007199254740993}'))
      .toThrow('Unsafe JSON integer without source text.');
  } finally {
    withoutSource.mockRestore();
  }
});

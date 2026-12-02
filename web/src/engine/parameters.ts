export type Param = string | boolean | null | bigint | Param[] | { [name: string]: Param };

// Relate accepts decimal JSON tokens. Keep integers out of Number on the write path too.
export function bind(value: Param): string {
  if (typeof value === 'bigint') return value.toString();
  if (Array.isArray(value)) return `[${value.map(bind).join(',')}]`;
  if (value !== null && typeof value === 'object') {
    return `{${Object.entries(value).map(([key, item]) => `${JSON.stringify(key)}:${bind(item)}`).join(',')}}`;
  }
  return JSON.stringify(value);
}

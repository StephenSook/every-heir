export function holdingsMatchExcerpt(query: string): string {
  return query.match(/^MATCH\b[\s\S]*?(?=\r?\nWITH\b)/m)?.[0] ?? '';
}

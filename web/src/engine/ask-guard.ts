// The Ask box refuses a path pattern with no upper bound before Relate sees it. On this graph
// such a query can run until the engine stops (measured 2026-12-04: about 5 s in Chromium and
// WebKit, with no answer in Firefox), so the box asks for a bound instead.

export const unboundedPathMessage =
  "This query follows relationships with no upper bound, so it could run until the engine stops."
  + " Add an upper bound, like [*..6]. The app's own path query stops at 30 generations.";

// Comments, strings and backtick names, which can hold path-like text that isn't a pattern.
const quoted = /\/\/[^\r\n]*|\/\*[\s\S]*?\*\/|'(?:\\[\s\S]|[^'\\])*'|"(?:\\[\s\S]|[^"\\])*"|`(?:``|[^`])*`/g;
// A variable-length relationship: the part after * inside [ ].
const varLength = /\[[^[\]]*\*\s*(\d+)?\s*(\.\.\s*(\d+)?)?\s*\]/g;
// A quantifier with no upper bound: {n,} or { , }.
const openRange = /\{\s*\d*\s*,\s*\}/;
// A + or * quantifier after a relationship or after a group, which closes with )) (its last
// node, then the group). One ) then * is arithmetic, like (a / b) * (c / d) in holdings.cypher.
const postfix = /(?:\)\s*\)|-|>)\s*[+*]\s*(?=[(<-]|\bRETURN\b|\bWHERE\b|$)/i;

export function unboundedPath(statement: string): boolean {
  const text = statement.replace(quoted, ' ');
  for (const [, low, range, high] of text.matchAll(varLength)) {
    // [*] and [*n..] and [*..] have no upper bound. [*n] and [*..m] do.
    if ((low === undefined && range === undefined) || (range !== undefined && high === undefined)) return true;
  }
  return openRange.test(text) || postfix.test(text);
}

import type { RelateDb } from '@relate/relate-wasm';
import { query } from './graph';
import { DataError } from './trap';

// The loop a refused link would close, read with the shared cypher/loop_path.cypher and
// cypher/married_link_path.cypher inside the trial graph, as engine.py and the phones read it.
// ids runs round the loop and ends where it starts; links[i] joins ids[i] to ids[i + 1], and
// exactly one link is the one the edit tried to add.
export type LoopLink = { rel: 'CHILD_OF' | 'MARRIED'; proposed: boolean };
export type Loop = { ids: string[]; links: LoopLink[] };

const childOf = (proposed = false): LoopLink => ({ rel: 'CHILD_OF', proposed });

// The guard has already refused the edit; the loop is extra evidence. A query error or an empty
// answer gives no loop, and the refusal goes out as it would without one. A trap still throws.
function read(build: () => Loop | undefined): Loop | undefined {
  try {
    return build();
  } catch (error) {
    if (error instanceof DataError) return undefined;
    throw error;
  }
}

// A child linked to their own descendant: the recorded line from the parent down to the child,
// closed by the proposed link back up.
export function cycleLoop(db: RelateDb, child: string, parent: string): Loop | undefined {
  if (child === parent) return { ids: [child, child], links: [childOf(true)] };
  return read(() => {
    const [row] = query<{ ids: string[] }>(db, 'loop_path', { pairs: [[parent, child]] });
    if (!row || row.ids.length < 2) return undefined;
    return { ids: [...row.ids, parent], links: [...row.ids.slice(1).map(() => childOf()), childOf(true)] };
  });
}

// A child link that would put a married couple in one line: the lower part of the line, the
// proposed link, the upper part, closed by the recorded marriage.
export function childMarriedLoop(db: RelateDb, child: string, parent: string): Loop | undefined {
  return read(() => {
    const [row] = query<{ ids: string[] }>(db, 'married_link_path', { child, parent });
    const at = row ? row.ids.findIndex((id, index) => id === child && row.ids[index + 1] === parent) : -1;
    if (at < 0) return undefined;
    const links = row.ids.slice(1).map((_, index) => childOf(index === at));
    return { ids: [...row.ids, row.ids[0]], links: [...links, { rel: 'MARRIED', proposed: false }] };
  });
}

// A marriage between two people already in one line: that line, closed by the proposed marriage.
export function marriageLoop(db: RelateDb, a: string, b: string): Loop | undefined {
  return read(() => {
    const [row] = query<{ ids: string[] }>(db, 'loop_path', { pairs: [[a, b], [b, a]] });
    if (!row || row.ids.length < 2) return undefined;
    return { ids: [...row.ids, row.ids[0]], links: [...row.ids.slice(1).map(() => childOf()), { rel: 'MARRIED', proposed: true }] };
  });
}

// The loop as a Cypher path with names, such as (J. C. Reed)-[:CHILD_OF]->(J. J. Reed).
export function loopParts(loop: Loop, name: (id: string) => string) {
  return loop.links.map((link, index) => ({
    from: name(loop.ids[index]),
    rel: link.rel === 'MARRIED' ? '-[:MARRIED]-' : '-[:CHILD_OF]->',
    proposed: link.proposed,
    to: name(loop.ids[index + 1]),
  }));
}

import type { RelateDb } from '@relate/relate-wasm';
import { query } from './graph';

// Why a relative took no share at a settled death, as cypher/left_out.cypher reads it from the
// graph. The words are the CLI's (src/everyheir/cli.py LEFT_OUT_WORDING), and
// web/tests/fixtures/left-out.json holds the CLI's own lines to check them against.
export const leftOutWording = {
  died_before: 'died before this death, {}',
  treated_as_died_before: 'treated as dying before this death under {}',
  took_dower: 'took dower, a life interest, in place of a share of the land',
  no_election: "the record shows she made no election of a child's part",
  line_taken_by_closer: "{} took this line's share",
  outside_the_line_that_took: 'the estate went to {}',
  unexplained: 'the graph does not explain why',
} as const;
export type LeftOutReason = keyof typeof leftOutWording;

// The same reasons in a few words, for a family card: short enough to sit beside a share.
export const leftOutMark: Record<LeftOutReason, string> = {
  died_before: 'Died first',
  treated_as_died_before: 'Treated as died first',
  took_dower: 'Took dower',
  no_election: 'Made no election',
  line_taken_by_closer: 'Closer heir took it',
  outside_the_line_that_took: 'Estate went elsewhere',
  unexplained: 'Took nothing',
};

export type LeftOut = { person: string; name: string; reason: LeftOutReason; why: string };

/** Each spouse, descendant, parent and sibling who took no share at this settled death, by id. */
export function readLeftOut(db: RelateDb, decedent: string): LeftOut[] {
  return query<{ person: string; name: string | null; reason: LeftOutReason; details: string[] }>(db, 'left_out', { x: decedent })
    .map(({ person, name, reason, details }) => {
      const wording: string | undefined = leftOutWording[reason];
      if (wording === undefined) throw new Error(`left_out.cypher gave an unknown reason: ${reason}`);
      // A replacer function, so a name holding $& or $' is not read as a replacement pattern.
      return { person, name: name || person, reason, why: wording.replace('{}', () => details.join(', ')) };
    });
}

/** The CLI's line for one relative, word for word. */
export function leftOutLine({ name, reason, why }: Pick<LeftOut, 'name' | 'reason' | 'why'>): string {
  return reason === 'took_dower' ? `${name} ${why}` : `took nothing: ${name} (${why})`;
}

import type { RelateDb } from '@relate/relate-wasm';
import type { EditChange } from './edit-facts';
import { query, type Death } from './graph';

// The two answers a stopped death's one open question can have: the widow's election, or whether one
// relative outlived the person who died.
export type BothWaysAnswer = 'child_part' | 'dower' | 'outlived' | 'died_first';
export type BothWaysQuestion = {
  question: 'election' | 'survivorship';
  // The surviving spouse whose election is unknown, or the relative whose survival is.
  about: string;
  answers: { answer: BothWaysAnswer; change: EditChange }[];
};

type Kin = { id: string; status: string };
type Dates = { born_from: string | null; died_from: string | null; died_to: string | null; alive_on: string | null };

function shifted(day: string, days: number) {
  const date = new Date(`${day}T00:00:00Z`);
  date.setUTCDate(date.getUTCDate() + days);
  return date.toISOString().slice(0, 10);
}

/** Port of both_ways.question: the two answers to a refused death's one open question, as the edits
 * that enter them, or none. Only a death refused for one reason has one: the widow's election
 * (election_unknown), a child's part then dower, or whether the one relative the record gives no
 * death outlived the person who died (survivorship_unclear): alive the day after the death's last
 * possible day, then dead the day before its first, where the relative's recorded dates allow it.
 * The engine gives election_unknown only under a rule that asks for an election and covers this
 * spouse, so a husband under a widow-only rule (spouse_not_covered) never gets here. */
export function bothWaysQuestion(db: RelateDb, death: Pick<Death, 'person' | 'settled' | 'codes'>): BothWaysQuestion | undefined {
  if (death.settled || death.codes.length !== 1) return undefined;
  const [code] = death.codes;
  const x = death.person;
  const spouses = query<Kin>(db, 'spouses', { x });
  if (code === 'election_unknown') {
    const surviving = spouses.filter(({ status }) => status === 'survives').map(({ id }) => id);
    if (surviving.length !== 1) return undefined;
    return { question: 'election', about: surviving[0], answers: (['child_part', 'dower'] as const)
      .map((election) => ({ answer: election, change: { kind: 'record_election', id: x, election } })) };
  }
  if (code !== 'survivorship_unclear') return undefined;
  const kin = [...spouses, ...query<Kin>(db, 'descendants', { x })];
  const unclear = [...new Set(kin.filter(({ status }) => status === 'unclear').map(({ id }) => id))];
  if (unclear.length !== 1) return undefined;
  const [other] = unclear;
  const [died] = query<Dates>(db, 'person_dates', { id: x });
  const [dates] = query<Dates>(db, 'person_dates', { id: other });
  if (!died?.died_from || !died.died_to || !dates || dates.died_from !== null) return undefined;
  const before = shifted(died.died_from, -1);
  if ([dates.born_from, dates.alive_on].some((day) => day !== null && day > before)) return undefined;
  return { question: 'survivorship', about: other, answers: [
    { answer: 'outlived', change: { kind: 'move_dates', id: other, alive_on: shifted(died.died_to, 1) } },
    { answer: 'died_first', change: { kind: 'move_dates', id: other, died: [before, before] } },
  ] };
}

import type { FamilyExport } from '../engine/export-types';
import type { Holding } from '../engine/verify';
import { deathOf } from './refusal-text';
import { reasonsQuestion } from './stop-reasons';

type ToSettle = NonNullable<FamilyExport['to_settle']>;
type Part = ToSettle['holds'][number];
type Facts = Pick<FamilyExport['facts'], 'people' | 'tracts'>;

// A name ends the sentence with its own period where it has one ("James Payton, Sr.").
const sentence = (text: string) => text.endsWith('.') ? text : `${text}.`;
const capital = (text: string) => text.charAt(0).toUpperCase() + text.slice(1);

// A tract can represent an interest in a larger property. Keep the scope in its recorded name.
export function singleTractInterest(tracts: Facts['tracts']) {
  if (tracts.length !== 1) return undefined;
  const { name } = tracts[0];
  return /\binterest\b/i.test(name) ? name : undefined;
}

// Keep the engine's fractions. Name each tract if there are several or the only tract is an interest.
function landParts(list: readonly Part[], facts: Facts) {
  const tracts = new Map(facts.tracts.map(({ id, name }) => [id, name]));
  const useLand = facts.tracts.length === 1 && !singleTractInterest(facts.tracts);
  const of = (id: string) => useLand ? 'the land' : tracts.get(id) ?? id;
  return list.map(({ tract, num, den }) => `${num === '1' && den === '1' ? 'the whole' : `${num}/${den}`} of ${of(tract)}`)
    .join(' and ');
}

/** What the record's stuck land waits on: the refused death first, then each
 * estate waiting on it, in the engine's order. Each names the parts of the land it holds, in the
 * engine's own fractions, and the refused death the question its reasons ask, where they ask one
 * (stop-reasons.ts reasonsQuestion), or how many reasons stop it. It never says a fact settles the
 * land: to_settle claims no count of facts, and adding one can show another is missing (Bell's first
 * dated child still refuses). A dated land view supplies its holdings, so it only names shares
 * still held by the refused estate on that date. */
export function landWaiting(found: ToSettle | undefined, facts: Facts,
  rows?: readonly Holding[]): { land: string; worksheet: string[] } | undefined {
  if (!found) return undefined;
  const holds = rows?.filter(({ owner, died_unsettled }) => owner === found.death && died_unsettled)
    .map(({ tract, num, den }) => ({ tract, num: num.toString(), den: den.toString() })) ?? found.holds;
  if (!holds.length) return undefined;
  const names = new Map(facts.people.map(({ id, name }) => [id, name]));
  const name = (id: string) => names.get(id) ?? id;
  const parts = landParts(holds, facts);
  const count = found.codes.length === 1 ? '1 reason' : `${found.codes.length} reasons`;
  const waitsOn = (question: string | undefined) => question
    ? `${parts} waits on ${sentence(question)}`
    : `${parts} waits on ${sentence(deathOf(name(found.death)))} It is stopped for ${count}.`;
  const short = reasonsQuestion(found.codes, found.messages);
  const named = reasonsQuestion(found.codes, found.messages, true);
  return {
    land: `In the record, ${waitsOn(short)}`,
    worksheet: [capital(waitsOn(named)), ...found.waiting.map(({ person, holds }) =>
      `${capital(landParts(holds, facts))}: the estate of ${name(person)}, waiting on ${sentence(deathOf(name(found.death)))}`)],
  };
}

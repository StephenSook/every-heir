import type { OwnStep } from '../engine/own-family';
import type { FamilyFileValues } from './family-file';

export type MarriageRow = { id: string; partner: string; spouse: string; sex: '' | 'F' | 'M' };

/** One add_marriage call per row, between the person picked under "Married to" and the spouse. */
export function marriageCalls(rows: readonly MarriageRow[]): OwnStep[] {
  return rows.map(({ partner, spouse }): OwnStep => ({ call: 'add_marriage', args: { a: partner, b: spouse } }));
}

/** The marriages the first holder's own death counts: the ones the first holder is part of. */
export function holderMarriages(rows: readonly MarriageRow[], holder: string) {
  return rows.filter(({ partner }) => partner === holder).map(({ spouse, sex }) => ({ spouse, sex }));
}

/** For each settled death of someone other than the first holder with no marriage entered, the
 * line that says the shares assume no spouse survived. The engine settles such a death as if
 * none did, so the worksheet names that assumption. */
export function noSpouseLines(
  deaths: readonly { person: string; settled: boolean }[],
  facts: {
    held: readonly { person: string }[];
    people: readonly { id: string; name: string }[];
    married: readonly { a: string; b: string }[];
  },
): Map<string, string> {
  const holders = new Set(facts.held.map(({ person }) => person));
  const married = new Set(facts.married.flatMap(({ a, b }) => [a, b]));
  const names = new Map(facts.people.map(({ id, name }) => [id, name]));
  return new Map(deaths
    .filter(({ person, settled }) => settled && !holders.has(person) && !married.has(person))
    .map(({ person }) => [person, `No surviving spouse was entered for ${names.get(person) ?? person}. This assumes none survived.`]));
}

/** The saved file's marriage rows, by heir row number. A marriage to the first holder has no partner. */
export function savedMarriages(rows: readonly MarriageRow[], holder: string, heirNumber: (id: string) => number):
  FamilyFileValues['marriages'] {
  return rows.map(({ partner, spouse, sex }) => ({
    spouse: heirNumber(spouse), sex, ...(partner === holder ? {} : { partner: heirNumber(partner) }),
  }));
}

/** Marriage rows opened from a saved file. A row without a partner is a marriage to the first holder. */
export function openedMarriages(rows: FamilyFileValues['marriages'], holder: string, heirId: (number: number) => string,
  newId: () => string): MarriageRow[] {
  return rows.map(({ partner, spouse, sex }) => ({
    id: newId(), partner: partner === undefined ? holder : heirId(partner), spouse: heirId(spouse), sex,
  }));
}

/** The first row whose two people an earlier row already married, in either order. One person can
 * be in two marriages to different people, such as a widow of two heirs who died one after the other. */
export function repeatedMarriage(rows: readonly MarriageRow[]): MarriageRow | undefined {
  const seen = new Set<string>();
  return rows.find(({ partner, spouse }) => {
    if (!partner || !spouse) return false;
    const pair = JSON.stringify([partner, spouse].sort());
    if (seen.has(pair)) return true;
    seen.add(pair);
    return false;
  });
}

/** A spouse entered with two different sexes in two marriages, by id. */
export function sexConflict(rows: readonly MarriageRow[]): string | undefined {
  const sexes = new Map<string, string>();
  return rows.find(({ spouse, sex }) => {
    if (!spouse || !sex) return false;
    const known = sexes.get(spouse);
    if (known && known !== sex) return true;
    sexes.set(spouse, sex);
    return false;
  })?.spouse;
}

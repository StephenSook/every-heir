import { useId } from 'preact/hooks';
import { stateNames, worksheetStates, type State } from '../engine/state-names';

export type LandChoice<Person extends string | number> = {
  state: State;
  homestead: { person: Person; answer: boolean }[];
};
export type ExtraLand<Person extends string | number> = LandChoice<Person> & { name: string; share: string; holder: Person };
// complete: all descendants are listed. rights: the estate record shows nothing changes the usual
// shares (special_rights_resolved). parents and survival: the two Alabama facts.
export type StateEvidence<Person extends string | number> = {
  person: Person; born?: string; complete?: boolean; rights?: boolean; parents?: boolean; survival?: boolean;
};
export type EstateAnswer = 'rights' | 'parents' | 'survival';
export type StateFields<Person extends string | number> = {
  primary: LandChoice<Person>;
  extra: ExtraLand<Person>[];
  people: StateEvidence<Person>[];
};

export const firstLand: LandChoice<string> = { state: 'GA', homestead: [] };

// A person's row without the named answers. The keys go, rather than staying with no value: a
// family file names only the answers it holds, and its reader refuses any other key.
export function withoutAnswers<Person extends string | number>(
  row: StateEvidence<Person>, answers: readonly (keyof StateEvidence<Person>)[],
): StateEvidence<Person> {
  return Object.fromEntries(Object.entries(row).filter(([key]) =>
    !(answers as readonly string[]).includes(key))) as StateEvidence<Person>;
}

export function stateLandAfterDeathEdit(
  fields: StateFields<string>, id: string,
  before: readonly [string, string] | undefined, after: readonly [string, string] | undefined,
): StateFields<string> {
  if (before?.[0] === after?.[0] && before?.[1] === after?.[1]) return fields;
  const keepAnswer = ({ person }: { person: string }) => person !== id;
  return {
    ...fields,
    primary: { ...fields.primary, homestead: fields.primary.homestead.filter(keepAnswer) },
    extra: fields.extra.map((row) => ({ ...row, homestead: row.homestead.filter(keepAnswer) })),
    people: fields.people.map((row) => row.person === id ? withoutAnswers(row, ['rights', 'parents', 'survival']) : row),
  };
}

// A marriage that changes, goes or names another spouse clears the estate answers of everyone in
// it, before and after: an answer that nothing changes the usual shares (in New York, that
// EPTL 5-1.2 bars no spouse) was given about the marriage as it was.
export function stateLandAfterMarriageEdit(fields: StateFields<string>, people: readonly string[]): StateFields<string> {
  let changed = false;
  const rows = fields.people.map((row) => {
    if (!people.includes(row.person) || !['rights', 'parents', 'survival'].some((key) => key in row)) return row;
    changed = true;
    return withoutAnswers(row, ['rights', 'parents', 'survival']);
  });
  return changed ? { ...fields, people: rows } : fields;
}

export function mapStatePeople<A extends string | number, B extends string | number>(
  fields: StateFields<A>, person: (id: A) => B | undefined,
): StateFields<B> {
  function mapPeople<T extends { person: A }>(rows: T[]) {
    return rows.flatMap(({ person: id, ...row }) => {
      const mapped = person(id);
      return mapped === undefined ? [] : [{ ...row, person: mapped }];
    });
  }
  function land({ state, homestead }: LandChoice<A>): LandChoice<B> {
    return { state, homestead: state === 'FL' ? mapPeople(homestead) : [] };
  }
  return {
    primary: land(fields.primary),
    extra: fields.extra.map(({ name, share, holder, ...choice }) => {
      const mapped = person(holder);
      if (mapped === undefined) throw new Error('Choose a first holder for each tract.');
      return { ...land(choice), name, share, holder: mapped };
    }),
    people: mapPeople(fields.people),
  };
}

export function StateLandFields({ value, people, change }: {
  value: LandChoice<string>; people: { id: string; name: string }[];
  change: (value: LandChoice<string>) => void;
}) {
  return <>
    <label>State <select value={value.state} onChange={(event) =>
      change({ state: event.currentTarget.value as State, homestead: [] })}>
      {worksheetStates.map((state) => <option value={state} key={state}>{stateNames[state]}</option>)}
    </select></label>
    {value.state === 'FL' && people.map(({ id, name }) => {
      const recorded = value.homestead.find(({ person }) => person === id)?.answer;
      return <label key={id}>Was this tract {name}'s homestead at death?
        <select value={recorded === undefined ? '' : recorded ? 'yes' : 'no'} onChange={(event) => {
          const answer = event.currentTarget.value;
          const homestead = value.homestead.filter(({ person }) => person !== id);
          if (answer) homestead.push({ person: id, answer: answer === 'yes' });
          change({ ...value, homestead });
        }}><option value="">Not sure</option><option value="yes">Yes</option><option value="no">No</option></select>
      </label>;
    })}
  </>;
}

function YesNo({ question, value, descriptionId, change }: {
  question: string; value?: boolean; descriptionId?: string; change: (value: boolean | undefined) => void;
}) {
  return <label>{question}
    <select aria-describedby={descriptionId} value={value === undefined ? '' : value ? 'yes' : 'no'} onChange={(event) => {
      const answer = event.currentTarget.value;
      change(answer ? answer === 'yes' : undefined);
    }}><option value="">Not sure</option><option value="yes">Yes</option><option value="no">No</option></select>
  </label>;
}

export function CompleteChildren({ name, value, change }: {
  name: string; value?: boolean; change: (value: boolean | undefined) => void;
}) {
  return <YesNo question={`Are all of ${name}'s children, grandchildren and later generations listed?`} value={value} change={change} />;
}

// The Python engine reads special_rights_resolved for every death it settles on this land (North
// Carolina only with a surviving spouse, New York only with a spouse and no surviving descendant),
// and the two Alabama facts on Alabama land.
const usualShareStates: ReadonlySet<State> = new Set(['NY', 'NC', 'SC', 'TX', 'VA', 'AL']);

// Before replay, find where each person could receive land. Follow descendants even through a
// child who died first, since that child's descendants can inherit in their place.
export function estateStatesByPerson(
  holdings: readonly { holder: string; state: State }[],
  children: readonly { child: string; parent: string; eligible: string }[],
  marriages: readonly { partner: string; spouse: string }[],
): Map<string, Set<State>> {
  const candidates = new Map<string, Set<State>>();
  for (const { holder, state } of holdings) {
    if (!holder || !usualShareStates.has(state)) continue;
    const pending = [holder];
    for (const person of pending) {
      const states = candidates.get(person) ?? new Set<State>();
      if (states.has(state)) continue;
      states.add(state);
      candidates.set(person, states);
      for (const { child, parent, eligible } of children) {
        if (person === parent && child && eligible === 'yes') pending.push(child);
      }
      for (const { partner, spouse } of marriages) {
        if (person === partner && spouse) pending.push(spouse);
        if (person === spouse && partner) pending.push(partner);
      }
    }
  }
  return candidates;
}

export function stateLandAfterEstateStateEdit(
  fields: StateFields<string>,
  before: ReadonlyMap<string, ReadonlySet<State>>, after: ReadonlyMap<string, ReadonlySet<State>>,
): StateFields<string> {
  const people = fields.people.map((row) => {
    const previous = before.get(row.person);
    const current = after.get(row.person);
    const sameSize = (previous?.size ?? 0) === (current?.size ?? 0);
    if (sameSize && ![...(previous ?? [])].some((state) => !current?.has(state))) return row;
    return withoutAnswers(row, ['rights', 'parents', 'survival']);
  });
  return people.some((row, index) => row !== fields.people[index]) ? { ...fields, people } : fields;
}

// The family facts every estate answer was given against: each recorded death and day known alive,
// which decide who survives whom, every marriage, and every child link with its eligibility answer.
// An answer given before any of them changed may no longer hold: a North Carolina answer given
// while only a child survived says nothing about a spouse entered later, and an Alabama parent
// answer says nothing once a parent's link is gone. Rows still blank change nothing, and names
// aren't facts the answers rest on.
export function estateFacts(
  lives: readonly { id: string; evidence?: string; day: string; dayTo?: string }[],
  marriages: readonly { partner: string; spouse: string; sex?: string }[],
  children: readonly { child: string; parent: string; eligible?: string }[],
): string {
  return JSON.stringify([
    lives.filter(({ evidence, day }) => evidence || day).map(({ id, evidence, day, dayTo }) => [id, evidence, day, dayTo]),
    marriages.filter(({ partner, spouse }) => partner && spouse).map(({ partner, spouse, sex }) => [partner, spouse, sex]).sort(),
    children.filter(({ child, parent }) => child && parent).map(({ child, parent, eligible }) => [child, parent, eligible]).sort(),
  ]);
}

// Each person's estate answers, gone once the facts they were given against change.
export function stateLandAfterEstateFactsEdit(fields: StateFields<string>, before: string, after: string): StateFields<string> {
  if (before === after) return fields;
  const people = fields.people.map((row) => ['rights', 'parents', 'survival'].some((key) => key in row)
    ? withoutAnswers(row, ['rights', 'parents', 'survival']) : row);
  return people.some((row, index) => row !== fields.people[index]) ? { ...fields, people } : fields;
}

type FamilyLinks = {
  heirs: readonly { id: string; name: string }[];
  children: readonly { child: string; parent: string }[];
  marriages: readonly { partner: string; spouse: string }[];
};

export function alabamaParentNote(name: string, value: StateEvidence<string> | undefined, family: FamilyLinks) {
  if (value?.parents !== true) return undefined;
  const person = value.person;
  const linked = new Set([person]);
  for (const { child, parent } of family.children) {
    if (child === person) linked.add(parent);
    if (parent === person) linked.add(child);
  }
  for (const { partner, spouse } of family.marriages) {
    if (partner === person) linked.add(spouse);
    if (spouse === person) linked.add(partner);
  }
  const names = family.heirs.filter(({ id }) => !linked.has(id)).map(({ name }) => name.trim()).filter(Boolean);
  if (names.length) return `No link to ${name} for ${names.join(', ')}. A parent counts only with a child link.`;
}

export function EstateQuestions({ name, states, value, family, change }: {
  name: string; states?: ReadonlySet<State>; value?: StateEvidence<string>; family: FamilyLinks;
  change: (answer: EstateAnswer, value: boolean | undefined) => void;
}) {
  const noteId = useId();
  const newYorkId = useId();
  if (!states?.size) return null;
  const parentNote = states.has('AL') ? alabamaParentNote(name, value, family) : undefined;
  return <>
    <YesNo question={`Does ${name}'s estate record show that nothing changes the usual land shares?`}
      value={value?.rights} descriptionId={states.has('NY') ? newYorkId : undefined}
      change={(answer) => change('rights', answer)} />
    {states.has('NY') && <p class="own-hint" id={newYorkId}>
      For New York land, this includes N.Y. EPTL § 5-1.2, which can bar a spouse, for example after a divorce, a
      final separation judgment against the spouse, abandonment or a failure to support.
    </p>}
    {states.has('AL') && <>
      <div class="own-parent-question">
        <YesNo question={`Are all of ${name}'s parents who could inherit entered, each with a child link to ${name}?`}
          value={value?.parents} descriptionId={parentNote ? noteId : undefined}
          change={(answer) => change('parents', answer)} />
        {parentNote && <p class="own-hint" id={noteId}>{parentNote}</p>}
      </div>
      <YesNo question={`Does ${name}'s estate record show that each surviving heir lived at least five days after the death, counted as Ala. Code § 43-8-1(4) says?`}
        value={value?.survival} change={(answer) => change('survival', answer)} />
    </>}
  </>;
}

export function birthSpan(value: string): [string, string] {
  return /^\d{4}$/.test(value) ? [`${value}-01-01`, `${value}-12-31`] : [value, value];
}

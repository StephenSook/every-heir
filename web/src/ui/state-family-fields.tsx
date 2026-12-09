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
export type EstateAnswer = 'complete' | 'rights' | 'parents' | 'survival';
export type StateFields<Person extends string | number> = {
  primary: LandChoice<Person>;
  extra: ExtraLand<Person>[];
  people: StateEvidence<Person>[];
};

export const firstLand: LandChoice<string> = { state: 'GA', homestead: [] };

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
  };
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

function YesNo({ question, value, change }: {
  question: string; value?: boolean; change: (value: boolean | undefined) => void;
}) {
  return <label>{question}
    <select value={value === undefined ? '' : value ? 'yes' : 'no'} onChange={(event) => {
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
// Carolina only with a surviving spouse), and the two Alabama facts on Alabama land.
const usualShareStates: ReadonlySet<State> = new Set(['NC', 'SC', 'TX', 'VA', 'AL']);

export function EstateQuestions({ name, lands, value, change }: {
  name: string; lands: LandChoice<string>[]; value?: StateEvidence<string>;
  change: (answer: EstateAnswer, value: boolean | undefined) => void;
}) {
  const alabama = lands.some(({ state }) => state === 'AL');
  return <>
    {lands.some(({ state }) => usualShareStates.has(state)) && <YesNo value={value?.rights}
      question={`Does ${name}'s estate record show nothing changes the usual shares, such as a spouse's election or a life estate?`}
      change={(answer) => change('rights', answer)} />}
    {alabama && <>
      <YesNo question={`Are all of ${name}'s parents who could inherit listed?`} value={value?.parents}
        change={(answer) => change('parents', answer)} />
      <YesNo question={`Does ${name}'s estate record show each heir lived at least five days after ${name} died?`}
        value={value?.survival} change={(answer) => change('survival', answer)} />
    </>}
  </>;
}

export function birthSpan(value: string): [string, string] {
  return /^\d{4}$/.test(value) ? [`${value}-01-01`, `${value}-12-31`] : [value, value];
}

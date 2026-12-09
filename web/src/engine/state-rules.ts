// The attribute lets Node load this file too: the e2e specs import family-file.ts, which reaches it.
import release from './state-checks.json' with { type: 'json' };

export const stateNames = { GA: 'Georgia', FL: 'Florida', NY: 'New York' } as const;
export type State = keyof typeof stateNames;
export type OtherState = Exclude<State, 'GA'>;

type ExportedEra = (typeof release.states)[OtherState][number];
export type StateEra = Omit<ExportedEra, 'end_before' | 'gap_code'> & {
  end_before: string | null;
  gap_code: string | null;
};

export function erasFor(state: OtherState): readonly StateEra[] {
  return release.states[state];
}

export function releasedEra(era: Pick<StateEra, 'verified' | 'person_checked' | 'gap_code'>) {
  return era.verified && era.person_checked && era.gap_code === null;
}

export const worksheetStates: State[] = [
  'GA', ...(['FL', 'NY'] as const).filter((state) => erasFor(state).some(releasedEra)),
];

export function stateRuleParameters(era: StateEra) {
  return {
    ...era,
    floor_num: 0n, floor_den: 1n, requires_election: false, applies_to: 'either', unsettled_line_counts: [],
  };
}

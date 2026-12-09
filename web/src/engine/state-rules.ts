// The attribute lets Node load this file too: the e2e specs import family-file.ts, which reaches it.
import release from './state-release.json' with { type: 'json' };

export const stateNames = {
  GA: 'Georgia', FL: 'Florida', NY: 'New York', NC: 'North Carolina', SC: 'South Carolina', TX: 'Texas',
  VA: 'Virginia', AL: 'Alabama',
} as const;
export type State = keyof typeof stateNames;
export type OtherState = Exclude<State, 'GA'>;

// web/scripts/generate-state-checks.py lists each state with an era that passed its source checks
// and has a recorded person check. state-eras.ts holds the rule data itself.
export const worksheetStates: State[] = [
  'GA', ...(['FL', 'NY'] as const).filter((state) => release.released.includes(state)),
];

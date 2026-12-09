// What the page needs about the other states: their names, and which of them it may offer. It
// reads the small release list, so the page doesn't carry every statute quote. The worker reads
// the full rules in state-rules.ts. The attribute lets Node load this file too, as there.
import release from './state-release.json' with { type: 'json' };

export const stateNames = { GA: 'Georgia', FL: 'Florida', NY: 'New York' } as const;
export type State = keyof typeof stateNames;
export type OtherState = Exclude<State, 'GA'>;

const released: readonly string[] = release.released;

export const worksheetStates: State[] = [
  'GA', ...(['FL', 'NY'] as const).filter((state) => released.includes(state)),
];

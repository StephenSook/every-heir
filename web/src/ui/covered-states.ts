import { stateNames, worksheetStates, type State } from '../engine/state-names';

// Georgia's engine is checked against court opinions (the court check). The other states are
// checked against their statutes only, as each state card says.
export const courtCheckedStates: readonly State[] = ['GA'];

// The family form opens from this link with the state's land already chosen (FamilyEntry.tsx).
export function startStateHref(state: State) {
  return `#/?start=own&state=${state}`;
}

// The covered states as the worked example lists them: Georgia apart, then the others by name.
export function coveredStateGroups() {
  const court = (state: State) => courtCheckedStates.includes(state);
  const byName = (states: State[]) => states.sort((a, b) => stateNames[a].localeCompare(stateNames[b]));
  return [
    { label: 'Checked against court cases', court: true, states: byName(worksheetStates.filter(court)) },
    { label: 'Statute-checked', court: false, states: byName(worksheetStates.filter((state) => !court(state))) },
  ].filter(({ states }) => states.length);
}

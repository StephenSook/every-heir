import { stateNames, worksheetStates, type State } from '../engine/state-names';

// Georgia's engine has the full sealed court check (the court check page). The other states are
// statute-checked, and New York also has a smaller sealed check of four opinions (state-courts/),
// as its state card says.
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
    { label: 'Full court check', court: true, states: byName(worksheetStates.filter(court)) },
    { label: 'Statute-checked (New York also has a smaller court check)', court: false, states: byName(worksheetStates.filter((state) => !court(state))) },
  ].filter(({ states }) => states.length);
}

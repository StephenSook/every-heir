import refusalText from '../../../docs/refusals.json';

const reasons = new Map(refusalText.refusals.map(({ code, reason }) => [code, reason]));
// In a family typed in here, a refusal about missing heirs means none were entered, not that none
// lived, so it says what to add instead of stating a fact about the family.
const enteredHere: Readonly<Record<string, string>> = {
  no_heirs_in_scope: 'No spouse or descendant of this person is entered here. Add them to work out this death.',
};

export function deathRefusalReason(code: string, typedIn: boolean): string {
  return (typedIn ? enteredHere[code] : undefined) ?? reasons.get(code) ?? code;
}

export function deathNotWorkedOut(name: string, code: string, typedIn: boolean) {
  return `${name}'s death is not worked out: ${deathRefusalReason(code, typedIn)}`;
}

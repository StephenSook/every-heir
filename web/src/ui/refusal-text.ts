import refusalText from '../../../docs/refusals.json';

const catalogue = new Map(refusalText.refusals.map(({ code, reason, fix }) => [code, { reason, fix }]));
const reasons = new Map([...catalogue].map(([code, { reason }]) => [code, reason]));
// Codes the page shows before docs/refusals.json carries them (as_of_unclear arrives with the
// digest catalogue). The catalogue wins as soon as it has the code.
const pending: Readonly<Record<string, { reason: string; fix: string }>> = {
  as_of_unclear: {
    reason: 'The record gives a range for when a person who held a share died. It does not show whether the share had passed by the date you asked about.',
    fix: 'Ask about a date before the range or from its last day onward.',
  },
};

export function refusalCopy(code: string): { reason: string; fix: string } | undefined {
  return catalogue.get(code) ?? pending[code];
}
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

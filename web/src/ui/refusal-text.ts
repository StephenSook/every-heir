import refusalText from '../../../docs/refusals.json';

const catalogue = new Map(refusalText.refusals.map(({ code, reason, fix }) => [code, { reason, fix }]));
const reasons = new Map([...catalogue].map(([code, { reason }]) => [code, reason]));
// The reason and fix for a code come only from docs/refusals.json, the catalogue all three
// clients share.
export function refusalCopy(code: string): { reason: string; fix: string } | undefined {
  return catalogue.get(code);
}
// In a family typed in here, a refusal about missing heirs means none were entered, not that none
// lived, so it says what to add instead of stating a fact about the family.
const enteredHere: Readonly<Record<string, string>> = {
  no_heirs_in_scope: 'No spouse or descendant of this person is entered here. Add them to work out this death.',
};

export function deathRefusalReason(code: string, typedIn: boolean): string {
  return (typedIn ? enteredHere[code] : undefined) ?? reasons.get(code) ?? code;
}

// The catalogue's fix, unless the family-typed-in reason above already says what to add.
export function deathRefusalFix(code: string, typedIn: boolean): string | undefined {
  return typedIn && enteredHere[code] ? undefined : catalogue.get(code)?.fix;
}

// In a family typed in here, a later death stopped only because no one entered outlived that person
// reads as a next step, not an error. It may be complete (a spouse entered who died first), so it
// states only what the engine found and makes adding someone conditional.
export function nextStepText(name: string, codes: readonly string[], typedIn: boolean): string | undefined {
  if (!typedIn || !codes.length || codes.some((code) => code !== 'no_heirs_in_scope')) return undefined;
  return `Next: no one entered here outlived ${name}, so that death is not worked out. If a relative who did is missing, add them and work out shares again.`;
}

export function deathNotWorkedOut(name: string, code: string, typedIn: boolean) {
  return `${name}'s death is not worked out: ${deathRefusalReason(code, typedIn)}`;
}

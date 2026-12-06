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
  // Not "no one": someone entered can outlive them without being their heir (the 1899 prefill enters
  // J. C. Reed, alive in 1923, as J. J. Reed's child only). And "under the rules here": for a death
  // before 1998 the rules look only at a spouse and descendants, so a living sibling entered here
  // is not counted.
  return `Next: under the rules here, no one entered is an heir of ${name} who outlived that death, so it is not worked out. If one who did is missing, add them and work out shares again.`;
}

// "J. W. Davis's death" for a name; "the death of a daughter of Mollie Nunnally (the wife who died in
// 1950)" for a role the record names a person by (a lowercase start, or a closing parenthesis),
// where "'s" would land on the parenthesis.
export function deathOf(name: string, startsSentence = false) {
  if (!/^[a-z]/.test(name) && !/\)$/.test(name)) return `${name}'s death`;
  return `${startsSentence ? 'The' : 'the'} death of ${name}`;
}

export function deathNotWorkedOut(name: string, code: string, typedIn: boolean) {
  return `${deathOf(name, true)} is not worked out: ${deathRefusalReason(code, typedIn)}`;
}

// The spoken name of an owner's button in the land list. It holds the button's visible text in
// the same order (the name, "estate not worked out" when shown, then the share as printed), so a
// person who says what they see can press it (WCAG 2.5.3, Label in Name). The line count, which
// the button doesn't show, comes last.
export function ownerButtonLabel(name: string, num: bigint, den: bigint, paths: bigint, unsettled: boolean): string {
  const estate = unsettled ? ', estate not worked out' : '';
  return `${name}${estate}, ${num}/${den}, ${paths} ${paths === 1n ? 'line' : 'lines'} of descent`;
}

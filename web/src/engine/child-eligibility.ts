export const childEligibility = {
  // Engine documentation and refusal catalog at ff9486f, after this lane's engine pin.
  question: (child: string, parent: string) => `Is ${child} a birth child able to inherit from ${parent}: not adopted out, not born outside the marriage without proof, not the parent's killer?`,
};

// Only Yes adds a child link. No answer leaves the link unconfirmed; a definite No says the child
// isn't counted. Each code's card text is read from docs/refusals.json, never written here.
export function eligibilityRefusal(eligible: unknown): 'inheritance_unconfirmed' | 'child_not_eligible' | undefined {
  if (eligible === 'yes') return undefined;
  return eligible === 'no' ? 'child_not_eligible' : 'inheritance_unconfirmed';
}

export function childLineAssumptions(from: string, to: string, links: readonly { child: string; parent: string }[],
  names: ReadonlyMap<string, string>) {
  const visited = new Set<string>();
  function line(child: string): { child: string; parent: string }[] | undefined {
    if (child === from) return [];
    if (visited.has(child)) return;
    visited.add(child);
    for (const link of links) {
      if (link.child !== child) continue;
      const earlier = line(link.parent);
      if (earlier) return [...earlier, link];
    }
  }
  return (line(to) ?? []).map(({ child, parent }) =>
    `${names.get(child) ?? child} is treated as a birth child able to inherit from ${names.get(parent) ?? parent}: not adopted out, not born outside the marriage without proof, not the parent's killer, as entered.`);
}

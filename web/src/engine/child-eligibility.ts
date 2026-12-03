export const childEligibility = {
  // Engine documentation and refusal catalog at ff9486f, after this lane's engine pin.
  question: (child: string, parent: string) => `Is ${child} a birth child able to inherit from ${parent}: not adopted out, not born outside the marriage without proof, not the parent's killer?`,
  code: 'inheritance_unconfirmed',
  reason: "This person isn't confirmed as able to inherit from this parent.",
  fix: "Link them only if they're a birth child of this parent, not adopted out, not born outside the marriage without proof, and not the parent's killer. The engine can't check these facts, so it doesn't work out shares through this link.",
};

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

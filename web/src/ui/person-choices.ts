export type PersonChoice = { value: string; label: string };

// The people a picker offers, named as typed. A name that repeats is numbered by its place in the
// list, so two heirs with one name can be told apart. Each name is counted once, in a Map, so the
// list costs one pass however many pickers show it.
export function personChoices(people: readonly { id: string; name: string }[]): PersonChoice[] {
  const named = people.filter(({ name }) => name.trim());
  const counts = new Map<string, number>();
  for (const { name } of named) counts.set(name.trim(), (counts.get(name.trim()) ?? 0) + 1);
  return named.map(({ id, name }, index) => ({
    value: id, label: (counts.get(name.trim()) ?? 0) > 1 ? `${name.trim()} (${index + 1})` : name.trim(),
  }));
}

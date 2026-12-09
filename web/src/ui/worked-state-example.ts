import example from '../engine/state-worked-example.json';
import { vectorFamily } from '../engine/state-vector';

export function workedStateExample() {
  // basis is the vector's own reason for each state's shares, shown with the example.
  return { family: vectorFamily(example.family as Parameters<typeof vectorFamily>[0]), asof: example.as_of, basis: example.basis };
}

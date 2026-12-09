import { examples } from '../../../vectors/states.json';
import { vectorFamily } from '../engine/state-vector';

export function workedStateExample() {
  const example = examples.find(({ id }) => id === 'ga-fl-shared-child');
  if (!example) throw new Error('The worked example is missing.');
  // basis is the vector's own reason for each state's shares, shown with the example.
  return { family: vectorFamily(example.family as Parameters<typeof vectorFamily>[0]), asof: example.as_of, basis: example.basis };
}

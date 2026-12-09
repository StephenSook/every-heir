import { examples } from '../../../vectors/states.json';
import { vectorFamily } from '../engine/state-vector';

export function workedStateExample() {
  const example = examples.find(({ id }) => id === 'ga-fl-shared-child');
  if (!example) throw new Error('The worked example is missing.');
  return { family: vectorFamily(example.family as Parameters<typeof vectorFamily>[0]), asof: example.as_of };
}

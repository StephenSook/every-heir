import type { Person } from '../engine/export-types';
import type { Snapshot } from '../engine/protocol';
import { refusalCopy } from './refusal-text';

// A build without the catalogue row stops here instead of showing an empty card.
const copy = refusalCopy('as_of_unclear') ?? (() => {
  throw new Error('docs/refusals.json has no as_of_unclear row');
})();

export function AsOfRefusal({ snapshot: { asof, unclear }, people }: {
  snapshot: Snapshot;
  people: ReadonlyMap<string, Person>;
}) {
  return <article class="refusal-toast" role="alert" data-holdings-asof={asof}>
    <code>as_of_unclear</code>
    {unclear.map((id) => {
      const person = people.get(id);
      return <p key={id}>{person?.name ?? id} died between {person?.died_from} and {person?.died_to}.</p>;
    })}
    <p>{copy.reason}</p>
    <p>{copy.fix}</p>
  </article>;
}

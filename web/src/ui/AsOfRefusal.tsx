import type { Person } from '../engine/export-types';
import type { Snapshot } from '../engine/protocol';
import { dateText } from './answer';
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
      // The same long dates as the path view ("between January 1, 1898 and December 31, 1899").
      const range = person?.died_from && person.died_to
        ? `between ${dateText(person.died_from)} and ${dateText(person.died_to)}`
        : `between ${person?.died_from ?? '?'} and ${person?.died_to ?? '?'}`;
      return <p key={id}>{person?.name ?? id} died {range}.</p>;
    })}
    <p>{copy.reason}</p>
    <p>{copy.fix}</p>
  </article>;
}

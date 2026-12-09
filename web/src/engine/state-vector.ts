import type { StateFamily, StateHolding, StatePerson } from './state-worksheet';

type Range = string | [string, string];
type VectorPerson = Omit<StatePerson, 'born' | 'died'> & { born?: Range; died?: Range };
type VectorHolding = Omit<StateHolding, 'num' | 'den'> & { share: [number | bigint, number | bigint] };
type VectorFamily = Omit<StateFamily, 'people' | 'holdings'> & { people: VectorPerson[]; holdings: VectorHolding[] };

function dateEdge(value: string, last: boolean) {
  if (value.length === 4) return value + (last ? '-12-31' : '-01-01');
  if (value.length === 7) {
    const next = new Date(`${value}-01T00:00:00Z`);
    next.setUTCMonth(next.getUTCMonth() + 1, 0);
    return last ? next.toISOString().slice(0, 10) : `${value}-01`;
  }
  return value;
}

function span(range: Range | undefined): [string, string] | undefined {
  if (!range) return undefined;
  const [first, last] = typeof range === 'string' ? [range, range] : range;
  return [dateEdge(first, false), dateEdge(last, true)];
}

export function vectorFamily(vector: VectorFamily): StateFamily {
  return { ...vector,
    people: vector.people.map(({ born, died, ...person }) => ({ ...person, born: span(born), died: span(died) })),
    holdings: vector.holdings.map(({ share: [num, den], ...holding }) => ({
      ...holding, num: BigInt(num), den: BigInt(den),
    })),
  };
}

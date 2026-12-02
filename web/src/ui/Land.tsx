import { useRef, useState } from 'preact/hooks';
import type { FamilyExport } from '../engine/export-types';
import type { WorkerResponse } from '../engine/protocol';
import { AnswerHeadline } from './AnswerHeadline';
import { DateSlider, type DateTick } from './DateSlider';
import { LandBar } from './LandBar';
import { statutesFor } from './statutes';
import './land.css';

type Snapshot = Extract<WorkerResponse, { kind: 'holdings' }>;

export function Land({ family, initial, read, onRead, onError }: {
  family: FamilyExport;
  initial: Snapshot;
  read: (asof: string) => Promise<WorkerResponse>;
  onRead: (snapshot: Snapshot) => void;
  onError: () => void;
}) {
  const [snapshot, setSnapshot] = useState(initial);
  const [year, setYear] = useState(Number(initial.asof.slice(0, 4)));
  const [failed, setFailed] = useState(false);
  const wanted = useRef(initial.asof);
  const reading = useRef(false);
  const names = new Map(family.facts.people.map(({ id, name }) => [id, name]));
  const ticksByYear = new Map<number, DateTick>();
  for (const asof of Object.keys(family.expected).sort()) {
    const year = Number(asof.slice(0, 4));
    const deaths = family.facts.people.filter(({ id, died_to }) => died_to === asof
      && family.deaths.some((death) => death.settled && death.person === id)).map(({ name }) => name);
    const previous = ticksByYear.get(year);
    ticksByYear.set(year, { year, asof, deaths: [...(previous?.deaths ?? []), ...deaths] });
  }
  const ticks = [...ticksByYear.values()];

  async function choose(nextYear: number) {
    setYear(nextYear);
    const asof = ticksByYear.get(nextYear)?.asof ?? `${nextYear}-12-31`;
    wanted.current = asof;
    if (reading.current) return;
    reading.current = true;
    try {
      // If the slider changed during a query, only the newest result reaches the page.
      for (;;) {
        const date = wanted.current;
        const next = await read(date);
        if (date !== wanted.current) continue;
        if (next.kind !== 'holdings' || next.asof !== date) throw new Error('The date did not update.');
        setFailed(false);
        setSnapshot(next);
        onRead(next);
        break;
      }
    } catch {
      setYear(Number(snapshot.asof.slice(0, 4)));
      setFailed(true);
      onError();
    } finally {
      reading.current = false;
    }
  }

  return <>
    <AnswerHeadline title={family.title} asof={snapshot.asof} rows={snapshot.rows} />
    {snapshot.unclear.length > 0 && <p class="asof-note">Death date uncertain for {snapshot.unclear.map((id) => names.get(id) ?? id).join(', ')}.</p>}
    {failed && <p role="alert">The date did not update.</p>}
    <LandBar rows={snapshot.rows} asof={snapshot.asof} names={names}
      sources={(holding) => statutesFor(family, snapshot.asof, holding)}>
      <DateSlider ticks={ticks} year={year} choose={(year) => { void choose(year); }} />
    </LandBar>
  </>;
}

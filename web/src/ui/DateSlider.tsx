import { useId } from 'preact/hooks';

export type DateTick = { year: number; asof: string; deaths: string[] };

export function DateSlider({ ticks, year, choose }: { ticks: DateTick[]; year: number; choose: (year: number) => void }) {
  const sliderId = useId();
  const marksId = useId();
  const min = ticks[0].year - 1;
  const max = ticks[ticks.length - 1].year + 1;
  const previous = ticks.findLast((tick) => tick.year < year);
  const next = ticks.find((tick) => tick.year > year);
  const tick = ticks.find((tick) => tick.year === year);
  const value = tick?.deaths.length ? `${year}, ${tick.deaths.join(' and ')} died` : String(year);

  return <div class="date-slider">
    <div class="date-track">
      <label htmlFor={sliderId}>Year <strong aria-hidden="true">{year}</strong></label>
      <input id={sliderId} type="range" list={marksId} step={1} min={min} max={max} value={year}
        aria-valuetext={value}
        onInput={(event) => choose(event.currentTarget.valueAsNumber)}
        onKeyDown={(event) => {
          if (event.key !== 'PageUp' && event.key !== 'PageDown') return;
          event.preventDefault();
          choose(event.key === 'PageUp' ? (next?.year ?? max) : (previous?.year ?? min));
        }} />
      <datalist id={marksId}>{ticks.map((mark) => <option key={mark.year} value={mark.year} />)}</datalist>
    </div>
    <button type="button" disabled={!previous} onClick={() => previous && choose(previous.year)}>Previous death</button>
    <button type="button" disabled={!next} onClick={() => next && choose(next.year)}>Next death</button>
  </div>;
}

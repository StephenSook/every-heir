import { useId } from 'preact/hooks';

export type DateTick = { year: number; asof: string; deaths: string[] };

export function DateSlider({ ticks, asof, choose }: {
  ticks: DateTick[];
  asof: string;
  choose: (year: number | ((activeYear: number) => number)) => void;
}) {
  const year = Number(asof.slice(0, 4));
  const sliderId = useId();
  const marksId = useId();
  const min = ticks[0].year - 1;
  const max = ticks[ticks.length - 1].year + 1;
  const previous = ticks.findLast((tick) => tick.year < year);
  const next = ticks.find((tick) => tick.year > year);
  const tick = ticks.find((tick) => tick.asof === asof);
  const value = tick?.deaths.length ? `${year}, ${tick.deaths.join(' and ')} died` : String(year);

  return <div class="date-slider">
    <div class="date-track">
      <label htmlFor={sliderId}>Year <strong aria-hidden="true">{year}</strong></label>
      <input id={sliderId} type="range" list={marksId} step={1} min={min} max={max} value={year}
        aria-valuetext={value}
        onInput={(event) => {
          const requested = event.currentTarget.valueAsNumber;
          event.currentTarget.value = String(year);
          choose(requested);
        }}
        onKeyDown={(event) => {
          switch (event.key) {
            case 'ArrowLeft': case 'ArrowDown':
              choose((active) => Math.max(min, active - 1));
              break;
            case 'ArrowRight': case 'ArrowUp':
              choose((active) => Math.min(max, active + 1));
              break;
            case 'PageUp':
              choose((active) => ticks.find((mark) => mark.year > active)?.year ?? max);
              break;
            case 'PageDown':
              choose((active) => ticks.findLast((mark) => mark.year < active)?.year ?? min);
              break;
            case 'Home': choose(min); break;
            case 'End': choose(max); break;
            default: return;
          }
          event.preventDefault();
        }} />
      <datalist id={marksId}>{ticks.map((mark) => <option key={mark.year} value={mark.year} />)}</datalist>
    </div>
    <button type="button" disabled={!previous} onClick={() => previous && choose(previous.year)}>Previous death</button>
    <button type="button" disabled={!next} onClick={() => next && choose(next.year)}>Next death</button>
  </div>;
}

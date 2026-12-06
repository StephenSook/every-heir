import { useId, useLayoutEffect, useRef, useState } from 'preact/hooks';
import { dateText } from './answer';

export type DateTick = { year: number; asof: string; deaths: string[] };

type TickLabel = { text: string; row: number; offset: number };

function placeTickLabel(text: string, anchor: number, width: number, rowEnds: number[], measure: (text: string) => number) {
  const labelWidth = Math.ceil(measure(text));
  const lastStart = width - labelWidth - 1;
  const centered = Math.max(1, Math.min(lastStart, anchor - labelWidth / 2));
  const row = rowEnds.findIndex((end) => Math.max(end, centered) <= Math.min(anchor, lastStart));
  if (row === -1) return;
  const start = Math.max(rowEnds[row], centered);
  rowEnds[row] = start + labelWidth + 6;
  return { text, row, offset: start - anchor };
}

export function DateSlider({ ticks, steps, asof, choose }: {
  // One mark per year on the track; the year's date is its last death.
  ticks: DateTick[];
  // One step per death date, for Previous and Next death: two deaths in one year are two steps.
  steps: DateTick[];
  asof: string;
  choose: (year: number | ((activeYear: number) => number), date?: string) => void;
}) {
  const year = Number(asof.slice(0, 4));
  const sliderId = useId();
  const marksId = useId();
  const marks = useRef<HTMLDivElement>(null);
  const [labels, setLabels] = useState<(TickLabel | undefined)[]>([]);
  const min = ticks[0].year - 1;
  const max = ticks[ticks.length - 1].year + 1;
  const previous = steps.findLast((step) => step.asof < asof);
  const next = steps.find((step) => step.asof > asof);
  // A year's mark names every death that year. A day between marks names its full date and the
  // deaths on it, so two stops in one year never sound the same.
  const tick = ticks.find((tick) => tick.asof === asof);
  const step = tick ? undefined : steps.find((step) => step.asof === asof);
  const value = tick?.deaths.length ? `${year}, ${tick.deaths.join(' and ')} died`
    : step ? `${dateText(step.asof)}, ${step.deaths.join(' and ')} died` : String(year);

  useLayoutEffect(() => {
    const element = marks.current!;
    const style = getComputedStyle(element);
    const thumbSize = parseFloat(style.getPropertyValue('--date-thumb-size'));
    const font = `${style.fontWeight} ${style.fontSize} ${style.fontFamily}`;
    const context = document.createElement('canvas').getContext('2d');
    if (!context) return;

    const measure = (text: string) => context.measureText(text).width;
    let active = true;
    const placeLabels = () => {
      if (!active) return;
      context.font = font;
      const width = element.getBoundingClientRect().width;
      const rowEnds = [0, 0];
      setLabels(ticks.map(({ year, deaths }) => {
        const anchor = thumbSize / 2 + (year - min) / (max - min) * (width - thumbSize);
        return placeTickLabel(`${year} ${deaths.join(' and ')}`, anchor, width, rowEnds, measure)
          ?? placeTickLabel(String(year), anchor, width, rowEnds, measure);
      }));
    };
    placeLabels();
    const observer = new ResizeObserver(placeLabels);
    observer.observe(element);
    void document.fonts.load(font).then(placeLabels, placeLabels);
    return () => { active = false; observer.disconnect(); };
  }, [ticks, min, max]);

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
      <div class="date-ticks" ref={marks} aria-hidden="true">
        {ticks.map((mark, index) => {
          const label = labels[index];
          const progress = (mark.year - min) / (max - min);
          return <span key={mark.year} class="date-tick" data-tick-year={mark.year}
            style={{
              left: `calc((100% - var(--date-thumb-size)) * ${progress} + var(--date-thumb-size) / 2)`,
              top: `calc(var(--date-tick-row) * ${label?.row ?? 0})`,
            }}
            title={`${mark.year} ${mark.deaths.join(' and ')}`}>
            <span class="date-tick-anchor" />
            {label && <span class="date-tick-label" style={{ left: label.offset }}>{label.text}</span>}
          </span>;
        })}
      </div>
    </div>
    <button type="button" disabled={!previous} onClick={() => previous && choose(previous.year, previous.asof)}>Previous death</button>
    <button type="button" disabled={!next} onClick={() => next && choose(next.year, next.asof)}>Next death</button>
  </div>;
}

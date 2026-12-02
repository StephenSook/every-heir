import type { ComponentChildren } from 'preact';
import { useLayoutEffect, useRef, useState } from 'preact/hooks';
import type { Holding } from '../engine/verify';
import type { FamilyExport } from '../engine/export-types';
import { playLandCrossing, type LandCrossing } from '../motion/land-motion';
import { dateText } from './answer';
import { layoutLandBar, orderLandRows } from './land-layout';

export function LandBar({ rows, asof, names, selected, select, family, path, signatures, children, newHeir,
  crossing, childLinks, lightLines, finishCrossing }: {
  rows: Holding[];
  asof: string;
  names: ReadonlyMap<string, string>;
  selected?: string;
  newHeir?: string;
  select: (owner: string, button: HTMLButtonElement) => void;
  family: ComponentChildren;
  path: ComponentChildren;
  signatures: ComponentChildren;
  children: ComponentChildren;
  crossing?: LandCrossing;
  childLinks: FamilyExport['facts']['child_of'];
  lightLines: (owners: string[]) => void;
  finishCrossing: (crossing: LandCrossing) => void;
}) {
  const strip = useRef<HTMLDivElement>(null);
  const overlay = useRef<HTMLDivElement>(null);
  const detailStrip = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(0);
  const [openTail, setOpenTail] = useState(false);
  const ordered = orderLandRows(rows);
  const { segments } = layoutLandBar(ordered, width);
  const tail = segments.find((segment) => segment.kind === 'tail');
  const small = new Set(tail?.members.map(({ row }) => row.owner));
  const columns = segments.map(({ weight }) => `minmax(0, ${weight}fr)`).join(' ');
  const detailColumns = tail?.members.map(({ weight }) => `minmax(0, ${weight}fr)`).join(' ') ?? '';

  useLayoutEffect(() => {
    const element = strip.current!;
    const observer = new ResizeObserver(([entry]) => setWidth(entry.contentRect.width));
    observer.observe(element);
    return () => observer.disconnect();
  }, []);
  useLayoutEffect(() => { strip.current!.style.gridTemplateColumns = columns; }, [columns]);
  useLayoutEffect(() => {
    if (!crossing) return;
    const element = strip.current!;
    const finish = () => finishCrossing(crossing);
    const stop = playLandCrossing(overlay.current!, element.clientWidth, element.clientHeight, crossing, childLinks, lightLines, finish);
    if (!stop) finish();
    return stop;
  }, [crossing, childLinks, lightLines, finishCrossing]);
  useLayoutEffect(() => {
    if (detailStrip.current) detailStrip.current.style.gridTemplateColumns = detailColumns;
  }, [openTail, detailColumns]);

  return <>
    <div class="land-stage" aria-hidden="true">
      <div class="land-strip" ref={strip}>
        {segments.map((segment) => {
          const owner = segment.kind === 'owner' ? segment.row.owner : undefined;
          return <span key={owner ?? segment.kind} data-segment={segment.kind}
            data-new-heir={owner !== undefined && owner === newHeir || undefined}
            class={owner && owner === selected ? 'land-selected' : ''} />;
        })}
      </div>
      <div class="land-motion" ref={overlay} />
    </div>
    {children}
    {tail && <button type="button" class="tail-toggle" aria-expanded={openTail}
      onClick={() => setOpenTail(!openTail)}>{tail.members.length} small {tail.members.length === 1 ? 'share' : 'shares'}</button>}
    {tail && openTail && <div class="land-strip land-strip-detail" ref={detailStrip} aria-hidden="true">
      {tail.members.map(({ row }) => <span key={row.owner} data-segment="owner" />)}
    </div>}
    <div class="land-details">
      <div class="land-rail">
        {path}
        {signatures}
        <ol class="land-owners" role="list" aria-label={`Owners of the tract on ${dateText(asof)}`} data-holdings-asof={asof}
          onKeyDown={(event) => {
            if (event.key !== 'ArrowLeft' && event.key !== 'ArrowRight') return;
            const buttons = [...event.currentTarget.querySelectorAll<HTMLButtonElement>('button')];
            const index = buttons.indexOf(document.activeElement as HTMLButtonElement);
            if (index < 0) return;
            event.preventDefault();
            buttons[index + (event.key === 'ArrowRight' ? 1 : -1)]?.focus();
          }}>
          {ordered.filter(({ owner }) => openTail || !small.has(owner)).map((holding) => {
            const { owner, num, den, paths } = holding;
            const name = names.get(owner) ?? owner;
            return <li key={owner} data-owner={owner} data-num={String(num)} data-den={String(den)} data-paths={String(paths)}>
              <button type="button" aria-expanded={selected === owner}
                aria-label={`${name}, ${num} over ${den}, ${paths} ${paths === 1n ? 'line' : 'lines'} of descent`}
                onClick={(event) => select(owner, event.currentTarget)}>
                <span>{name}</span><strong>{num.toString()}/{den.toString()}</strong>
              </button>
            </li>;
          })}
        </ol>
      </div>
      {family}
    </div>
  </>;
}

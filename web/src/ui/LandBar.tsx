import type { ComponentChildren } from 'preact';
import { useLayoutEffect, useRef, useState } from 'preact/hooks';
import type { Holding } from '../engine/verify';
import { dateText } from './answer';
import { layoutLandBar } from './land-layout';

type Quote = { key: string; cite: string; text: string };

export function LandBar({ rows, asof, names, sources, children }: {
  rows: Holding[];
  asof: string;
  names: ReadonlyMap<string, string>;
  sources: (holding: Holding) => Quote[];
  children: ComponentChildren;
}) {
  const strip = useRef<HTMLDivElement>(null);
  const detailStrip = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(0);
  const [openOwner, setOpenOwner] = useState<string>();
  const [openTail, setOpenTail] = useState(false);
  const ordered = [...rows].sort((a, b) => {
    const delta = b.num * a.den - a.num * b.den;
    return delta < 0n ? -1 : delta > 0n ? 1 : 0;
  });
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
    if (detailStrip.current) detailStrip.current.style.gridTemplateColumns = detailColumns;
  }, [openTail, detailColumns]);

  return <>
    <div class="land-strip" ref={strip} aria-hidden="true">
      {segments.map((segment) => {
        const owner = segment.kind === 'owner' ? segment.row.owner : undefined;
        return <span key={owner ?? segment.kind} data-segment={segment.kind} class={owner === openOwner && owner ? 'land-selected' : ''} />;
      })}
    </div>
    {children}
    {tail && <button type="button" class="tail-toggle" aria-expanded={openTail}
      onClick={() => setOpenTail(!openTail)}>{tail.members.length} small {tail.members.length === 1 ? 'share' : 'shares'}</button>}
    {tail && openTail && <div class="land-strip land-strip-detail" ref={detailStrip} aria-hidden="true">
      {tail.members.map(({ row }) => <span key={row.owner} data-segment="owner" />)}
    </div>}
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
        const open = openOwner === owner;
        const sourcesOfShare = open ? sources(holding) : [];
        return <li key={owner} data-owner={owner} data-num={String(num)} data-den={String(den)} data-paths={String(paths)}>
          <button type="button" aria-expanded={open}
            aria-label={`${name}, ${num} over ${den}, ${paths} ${paths === 1n ? 'line' : 'lines'} of descent`}
            onClick={() => setOpenOwner(open ? undefined : owner)}>
            <span>{name}</span><strong>{num.toString()}/{den.toString()}</strong>
          </button>
          {open && (sourcesOfShare.length > 0
            ? <ul class="land-sources">{sourcesOfShare.map(({ key, cite, text }) => <li key={key}><cite>{cite}</cite><p>{text}</p></li>)}</ul>
            : <p class="original-holding">Original holding from the court record.</p>)}
        </li>;
      })}
    </ol>
  </>;
}

import type { ComponentChildren } from 'preact';
import { useId, useLayoutEffect, useRef, useState } from 'preact/hooks';
import type { Holding } from '../engine/verify';
import type { FamilyExport } from '../engine/export-types';
import { playLandCrossing, type LandCrossing } from '../motion/land-motion';
import { dateText } from './answer';
import { courtFigureLine, opinionPage, type Figure } from './court-families';
import { landPattern, layoutLandBar, orderLandRows, planLandLabels, segmentRows, type LandPattern } from './land-layout';
import { ownerButtonLabel } from './owner-button-label';
import { deathOf } from './refusal-text';

// On a desktop the share path opens in the right column under the bar and the slider, which can
// start near the bottom of a laptop screen. When less than this much of the panel is in the window,
// bring the bar to just under the header, so the bar, the chosen segment and the start of the path
// (its total and sum) are in one view. A phone opens the path as a full sheet instead.
const panelInView = 240;

function bringPathIntoView(stage: HTMLElement, panel: HTMLElement) {
  if (matchMedia('(max-width: 899px)').matches) return;
  const top = panel.getBoundingClientRect().top;
  const header = document.querySelector('.site-header')?.getBoundingClientRect().bottom ?? 0;
  if (top >= header && top <= innerHeight - panelInView) return;
  const behavior = matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth';
  // In a window too short for the bar and the start of the path together, show the path.
  const margin = parseFloat(getComputedStyle(stage).scrollMarginBlockStart) || 0;
  const fits = header + margin + top - stage.getBoundingClientRect().top + panelInView <= innerHeight;
  (fits ? stage : panel).scrollIntoView({ block: 'start', behavior });
}

export function LandBar({ rows, asof, names, selected, select, family, path, signatures, children, newHeir,
  crossing, childLinks, lightLines, finishCrossing, refusal, stoppedLabel, under, court, waitingOn, stoppedWaiting, stoppedInterest }: {
  rows: Holding[];
  asof?: string;
  names: ReadonlyMap<string, string>;
  selected?: string;
  newHeir?: string;
  select: (owner: string, button: HTMLButtonElement) => void;
  family: (patterns: ReadonlyMap<string, LandPattern>) => ComponentChildren;
  path: ComponentChildren;
  signatures: ComponentChildren;
  refusal?: ComponentChildren;
  stoppedLabel?: string;
  // A share held by an estate the record stopped at, or one waiting on it: the name of the person whose
  // death it waits on, by owner. Its segment is hatched and labeled with that death. stoppedWaiting is
  // the same for a family stopped at its first death, whose whole bar is the stopped label.
  waitingOn?: ReadonlyMap<string, string>;
  stoppedWaiting?: string;
  stoppedInterest?: string;
  court?: { url: string; figures: Figure[] };
  // Shown under the bar's date controls: a what-if read from a death card.
  under?: ComponentChildren;
  children: ComponentChildren;
  crossing?: LandCrossing;
  childLinks: FamilyExport['facts']['child_of'];
  lightLines: (owners: string[]) => void;
  finishCrossing: (crossing: LandCrossing) => void;
}) {
  const stage = useRef<HTMLDivElement>(null);
  const strip = useRef<HTMLDivElement>(null);
  const rail = useRef<HTMLDivElement>(null);
  const ownerRail = useRef<HTMLDivElement>(null);
  const overlay = useRef<HTMLDivElement>(null);
  const detailStrip = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(0);
  const [measureLabel, setMeasureLabel] = useState<(text: string) => number>();
  const [openTail, setOpenTail] = useState(false);
  const waitingId = useId();
  const ordered = orderLandRows(rows);
  const layout = refusal || stoppedLabel ? undefined : layoutLandBar(ordered, width, waitingOn);
  const segments = layout?.segments ?? [];
  // A waiting share is labeled with the death it waits on, where the owner's name would go.
  const waitingLabels = new Map([...(waitingOn ?? [])].map(([owner, death]) =>
    [owner, `Waiting on ${deathOf(death)}`] as const));
  const labelNames = waitingLabels.size ? new Map([...names, ...waitingLabels]) : names;
  const labels = layout && measureLabel ? planLandLabels(layout, labelNames, width, measureLabel, newHeir) : [];
  // Every other owner keeps the pattern its place gives it.
  const pieces = segments.map((segment, index) => ({
    segment, pattern: segment.kind === 'owner' && waitingOn?.has(segment.row.owner) ? 'waiting' as const : landPattern(segment, index),
    owners: segmentRows(segment).map(({ owner }) => owner),
  }));
  const patterns = new Map(pieces.flatMap(({ pattern, owners }) => owners.map((owner) => [owner, pattern] as const)));
  const tailMembers = segments.flatMap((segment) => segment.kind === 'tail' ? segment.members : []);
  const small = new Set(tailMembers.map(({ row }) => row.owner));
  const columns = segments.map(({ weight }) => `minmax(0, ${weight}fr)`).join(' ');
  const detailColumns = tailMembers.map(({ weight }) => `minmax(0, ${weight}fr)`).join(' ');

  useLayoutEffect(() => {
    const element = strip.current!;
    const observer = new ResizeObserver(([entry]) => setWidth(entry.contentRect.width));
    observer.observe(element);
    return () => observer.disconnect();
  }, []);
  useLayoutEffect(() => {
    const { fontFamily, fontSize, fontWeight } = getComputedStyle(rail.current!);
    const context = document.createElement('canvas').getContext('2d');
    if (!context) return;
    const font = `${fontWeight} ${fontSize} ${fontFamily}`;
    let active = true;
    const measure = () => {
      if (!active) return;
      context.font = font;
      setMeasureLabel(() => (text: string) => context.measureText(text).width);
    };
    measure();
    void document.fonts.load(font).then(measure, measure);
    return () => { active = false; };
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
  // Runs after the path panel has opened (a child's layout effect runs first): when an owner is
  // chosen, or when a chosen owner's panel first shows (an owner link opened on an unclear date).
  const pathShown = !!path;
  useLayoutEffect(() => {
    const panel = selected ? ownerRail.current?.querySelector<HTMLElement>('[data-share-path]') : undefined;
    if (panel) bringPathIntoView(stage.current!, panel);
  }, [selected, pathShown]);

  // A click on the bar chooses the same owner as the owner list. The list stays the keyboard and
  // screen reader control: it holds the button the path's Close returns focus to.
  function chooseFromBar(owner: string) {
    const button = ownerRail.current?.querySelector<HTMLButtonElement>(`[data-owner="${CSS.escape(owner)}"] button`);
    if (button) select(owner, button);
  }

  return <>
    <div class="land-stage" aria-hidden={stoppedLabel ? undefined : 'true'} ref={stage}>
      <div class={stoppedLabel ? `land-strip land-strip-stopped${stoppedWaiting ? ' land-strip-waiting' : ''}`
        : refusal ? 'land-strip land-strip-empty' : 'land-strip'} ref={strip}>
        {stoppedLabel && stoppedWaiting && <p data-waiting-on><strong>
          Waiting on {deathOf(stoppedWaiting)}{stoppedInterest && ` for ${stoppedInterest}`}.
        </strong></p>}
        {stoppedLabel && <p>{stoppedLabel}</p>}
        {/* With no shares to draw, one plain line instead of an empty box. The stop card beside or
            below the bar gives the reason, so this stays out of the reading order. */}
        {refusal && <p>No shares on this date. <span class="land-empty-wide">See why on the right.</span>
          <span class="land-empty-narrow">See why below.</span></p>}
        {pieces.map(({ segment, pattern, owners }) => {
          const owner = segment.kind === 'owner' ? segment.row.owner : undefined;
          return <span key={owner ?? `${segment.kind}-${pattern}`} data-segment={segment.kind}
            data-pattern={pattern} data-segment-owners={JSON.stringify(owners)}
            data-waiting-on={owner !== undefined ? waitingOn?.get(owner) : undefined}
            data-new-heir={owner !== undefined && owner === newHeir || undefined}
            class={owner && owner === selected ? 'land-selected' : ''}
            onClick={owner ? () => chooseFromBar(owner) : segment.kind === 'tail' ? () => setOpenTail(!openTail) : undefined} />;
        })}
      </div>
      <div class="land-motion" ref={overlay} />
      <div class="land-labels" aria-hidden="true" data-labels-asof={asof} ref={rail}>
        {labels.map(({ start, end, left, right, text, folded, full, owners }) => <div key={owners[0]}>
          {folded && <span class="land-label-range" style={{ insetInlineStart: start, inlineSize: end - start }} />}
          {/* The bar is hidden from screen readers, and the owner list names everyone. The title
              shows each owner's full name and share on hover where the label shows less. */}
          <span class="land-label" data-label-owners={JSON.stringify(owners)} title={full}
            style={{ insetInlineStart: left, inlineSize: right - left }}>{text}</span>
        </div>)}
      </div>
    </div>
    {children}
    {tailMembers.length > 0 && <button type="button" class="tail-toggle" aria-expanded={openTail}
      onClick={() => setOpenTail(!openTail)}>{tailMembers.length} small {tailMembers.length === 1 ? 'share' : 'shares'}</button>}
    {tailMembers.length > 0 && openTail && <div class="land-strip land-strip-detail" ref={detailStrip} aria-hidden="true">
      {tailMembers.map(({ row }) => <span key={row.owner} data-segment="owner" data-pattern={patterns.get(row.owner)}
        data-segment-owners={JSON.stringify([row.owner])} data-waiting-on={waitingOn?.get(row.owner)}
        class={row.owner === selected ? 'land-selected' : ''}
        onClick={() => chooseFromBar(row.owner)} />)}
    </div>}
    {/* Under the date controls, not above them: an answer that arrives late must never push the
        slider or Previous and Next death out from under a click. */}
    {under}
    <div class="land-details">
      <div class="land-rail" ref={ownerRail}>
        {path}
        {signatures}
        {refusal ?? (!stoppedLabel && <ol class="land-owners" role="list" aria-label={asof ? `Owners of the tract on ${dateText(asof)}` : 'Original owners of the tract'}
          data-holdings-asof={asof}
          onKeyDown={(event) => {
            if (event.key !== 'ArrowLeft' && event.key !== 'ArrowRight') return;
            const buttons = [...event.currentTarget.querySelectorAll<HTMLButtonElement>('button')];
            const index = buttons.indexOf(document.activeElement as HTMLButtonElement);
            if (index < 0) return;
            event.preventDefault();
            buttons[index + (event.key === 'ArrowRight' ? 1 : -1)]?.focus();
          }}>
          {ordered.filter(({ owner }) => openTail || !small.has(owner)).map((holding, index) => {
            const { owner, num, den, paths, died_unsettled: unsettled } = holding;
            const name = names.get(owner) ?? owner;
            const waitingLabel = waitingLabels.get(owner);
            const descriptionId = waitingLabel ? `${waitingId}-waiting-${index}` : undefined;
            return <li key={owner} data-owner={owner} data-num={String(num)} data-den={String(den)} data-paths={String(paths)}>
              <button type="button" aria-expanded={selected === owner}
                aria-label={ownerButtonLabel(name, num, den, paths, !!unsettled)}
                aria-describedby={descriptionId}
                onClick={(event) => select(owner, event.currentTarget)}>
                {/* The spaces keep the visible text readable as words, so it matches the spoken name. */}
                <span class="land-owner-name"><span class="land-swatch" data-pattern={patterns.get(owner)} aria-hidden="true" />{name}</span>{' '}
                {unsettled && <><small class="land-owner-estate">estate not worked out</small>{' '}</>}
                <strong>{num.toString()}/{den.toString()}</strong>
              </button>
              {waitingLabel && <p class="land-owner-waiting" id={descriptionId}>{waitingLabel}</p>}
              {court?.figures.map((figure, index) => {
                // One owner's own figure. A figure for several owners together (Reed's 3/8 for the seven
                // plaintiffs) stays on the Check page, so a row never repeats a shared number.
                if (figure.tract !== holding.tract || figure.owner_ids.length !== 1 || figure.owner_ids[0] !== owner) return null;
                const line = courtFigureLine(figure);
                if (!line) return null;
                return <div class="land-court-figure" key={index}>
                  <p>{line}</p>
                  <details>
                    {/* Each Quote names its owner for a screen reader, so Reed's eight aren't eight alike. */}
                    <summary>Quote<span class="visually-hidden"> for {name}</span></summary>
                    <blockquote>{figure.quote}</blockquote>
                    <a href={opinionPage(court.url)} target="_blank" rel="noopener noreferrer">Read opinion</a>
                  </details>
                </div>;
              })}
            </li>;
          })}
        </ol>)}
      </div>
      {family(patterns)}
    </div>
  </>;
}

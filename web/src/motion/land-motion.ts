import type { FamilyExport } from '../engine/export-types';
import type { Snapshot } from '../engine/protocol';
import type { Holding } from '../engine/verify';
import { layoutLandBar, orderLandRows } from '../ui/land-layout';
import { crackDurationMs, drawCrackFrame } from './dither';
import { playFlip } from './flip';

export type LandCrossing = { before: Snapshot; after: Snapshot; deaths: string[] };

type Slot = { x: number; width: number; pattern: string };
type Piece = { width: number; source: string; branch: string; target: number };

function landSlots(rows: Holding[], width: number) {
  const { denominator, segments } = layoutLandBar(orderLandRows(rows), width);
  const slots = new Map<string, Slot>();
  let x = 0;
  for (const [index, segment] of segments.entries()) {
    const size = scale(segment.weight, denominator, width);
    if (segment.kind === 'owner') {
      slots.set(segment.row.owner, { x, width: size, pattern: String(index % 3) });
    } else if (segment.kind === 'tail') {
      let at = x;
      for (const { row, weight } of segment.members) {
        const part = scale(weight, denominator, width);
        slots.set(row.owner, { x: at, width: part, pattern: 'tail' });
        at += part;
      }
    }
    x += size;
  }
  return slots;
}

function scale(num: bigint, den: bigint, width: number) {
  return Number(num * 1_000_000_000n / den) * width / 1_000_000_000;
}

function childBranch(source: string, heir: string, links: FamilyExport['facts']['child_of']) {
  const seen = new Set<string>();
  const ancestors = [heir];
  for (const person of ancestors) {
    if (seen.has(person)) continue;
    seen.add(person);
    for (const { child, parent } of links) {
      if (child !== person) continue;
      if (parent === source) return person;
      ancestors.push(parent);
    }
  }
  return heir;
}

function surface(parent: HTMLElement, x: number, width: number) {
  const item = document.createElement('span');
  item.style.left = `${x}px`;
  item.style.width = `${width}px`;
  parent.append(item);
  return item;
}

const slideMs = 640; // 600 ms FLIP plus one 40 ms stagger.
const joinMs = 380;

export function playLandCrossing(overlay: HTMLElement, width: number, height: number, crossing: LandCrossing,
  children: FamilyExport['facts']['child_of'], lightLines: (owners: string[]) => void, finish: () => void) {
  const reduced = matchMedia('(prefers-reduced-motion: reduce)');
  if (reduced.matches || !height || !width) return;

  const { before, after, deaths } = crossing;
  const oldSlots = landSlots(before.rows, width);
  const newSlots = landSlots(after.rows, width);
  const piecesBySource = new Map<string, Piece[]>();
  const incoming = new Map<string, Piece[]>();
  for (const row of after.rows) {
    const slot = newSlots.get(row.owner)!;
    const paths = after.paths.find((entry) => entry.tract === row.tract && entry.owner === row.owner);
    if (!paths?.lines.length) return;
    let target = slot.x;
    for (const line of paths.lines) {
      const step = line.steps.find(({ from }) => deaths.includes(from));
      const source = step?.from ?? row.owner;
      if (!oldSlots.has(source)) return;
      const widthOfPiece = scale(line.product.num, line.product.den, width);
      const piece = { width: widthOfPiece, source,
        branch: step ? childBranch(source, step.to, children) : row.owner, target };
      target += widthOfPiece;
      const outgoing = piecesBySource.get(source) ?? [];
      outgoing.push(piece);
      piecesBySource.set(source, outgoing);
      const arrivals = incoming.get(row.owner) ?? [];
      arrivals.push(piece);
      incoming.set(row.owner, arrivals);
    }
  }
  if (!deaths.some((id) => piecesBySource.has(id))) return;

  const joins = [...incoming].filter(([owner, parts]) =>
    parts.length > 1 && parts.some(({ source }) => source !== owner));
  const canvas = document.createElement('canvas');
  const scaleFactor = devicePixelRatio || 1;
  canvas.width = Math.round(width * scaleFactor);
  canvas.height = Math.round(height * scaleFactor);
  const ink = canvas.getContext('2d');
  if (!ink) return;
  ink.scale(scaleFactor, scaleFactor);
  ink.fillStyle = getComputedStyle(overlay).getPropertyValue('--ink').trim();

  const primary: number[] = [];
  const fine: number[] = [];
  const fragments: { element: HTMLElement; x: number; target: number }[] = [];
  for (const [source, pieces] of piecesBySource) {
    const slot = oldSlots.get(source)!;
    const branches = new Map<string, Piece[]>();
    for (const piece of pieces) {
      const slivers = branches.get(piece.branch) ?? [];
      slivers.push(piece);
      branches.set(piece.branch, slivers);
    }
    let x = slot.x;
    for (const slivers of branches.values()) {
      if (x > slot.x && deaths.includes(source)) primary.push(x);
      for (const [index, { width: pieceWidth, target }] of slivers.entries()) {
        if (index > 0 && deaths.includes(source)) fine.push(x);
        const element = surface(overlay, x, pieceWidth);
        element.dataset.piece = '';
        element.dataset.pattern = slot.pattern;
        element.style.backgroundPositionX = `${slot.x - x}px`;
        fragments.push({ element, x, target });
        x += pieceWidth;
      }
    }
  }

  const effects: Animation[] = [];
  let frame = 0;
  let timer = 0;
  let stopped = false;
  function stop() {
    if (stopped) return;
    stopped = true;
    const wasJoining = overlay.dataset.phase === 'join';
    cancelAnimationFrame(frame);
    window.clearTimeout(timer);
    for (const effect of effects) effect.cancel();
    overlay.replaceChildren();
    delete overlay.dataset.phase;
    reduced.removeEventListener('change', stop);
    window.removeEventListener('resize', stop);
    if (wasJoining) lightLines([]);
    finish();
  }
  function join() {
    if (!joins.length) return stop();
    overlay.replaceChildren();
    overlay.dataset.phase = 'join';
    for (const [owner, parts] of joins) {
      const { x, width } = newSlots.get(owner)!;
      const seam = 100 * parts[0].width / width;
      const fill = surface(overlay, x, width);
      fill.dataset.joinOwner = owner;
      effects.push(fill.animate([
        { clipPath: `inset(0 ${100 - seam}% 0 ${seam}%)`, opacity: 1 },
        { clipPath: 'inset(0 0 0 0)', opacity: 1, offset: 0.58 },
        { clipPath: 'inset(0 0 0 0)', opacity: 0 },
      ], { duration: joinMs, easing: 'cubic-bezier(0.65, 0, 0.35, 1)', fill: 'both' }));
    }
    lightLines(joins.map(([owner]) => owner));
    timer = window.setTimeout(stop, joinMs);
  }
  function slide() {
    canvas.remove();
    overlay.dataset.phase = 'slide';
    const origin = overlay.getBoundingClientRect();
    for (const [index, { element, x, target }] of fragments.entries()) {
      element.style.left = `${target}px`;
      const box = element.getBoundingClientRect();
      const effect = playFlip(element, { x: origin.x + x, y: box.y, width: box.width, height: box.height },
        Math.min(index, 1), false);
      if (effect) effects.push(effect);
    }
    timer = window.setTimeout(join, slideMs);
  }

  overlay.append(canvas);
  overlay.dataset.phase = 'crack';
  reduced.addEventListener('change', stop);
  window.addEventListener('resize', stop);
  const began = performance.now();
  function crack(now: number) {
    const elapsed = Math.max(0, now - began);
    ink!.clearRect(0, 0, width, height);
    drawCrackFrame(ink!, { y: 0, height, splitXs: primary }, elapsed, false);
    drawCrackFrame(ink!, { y: 0, height, splitXs: fine }, (elapsed - 80) * crackDurationMs / (crackDurationMs - 80), false);
    if (elapsed >= crackDurationMs) slide();
    else frame = requestAnimationFrame(crack);
  }
  frame = requestAnimationFrame(crack);
  return stop;
}

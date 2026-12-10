import { useEffect, useState } from 'preact/hooks';
import { worksheetStates, type State } from '../engine/state-names';
import { courtCheckedStates, startStateHref } from './covered-states';
import './state-map.css';

export type StateShapes = { viewBox: string; states: Record<string, { name: string; d: string }> };
type Box = [left: number, top: number, right: number, bottom: number];

const pathData = /^M[\d .lMz-]+$/;

// The box a path covers, or nothing when it isn't the path the script writes: M and l, each with
// whole x y pairs, and z.
function pathBox(d: string): Box | undefined {
  const tokens = d.match(/[Mlz]|-?(?:\d+\.?\d*|\.\d+)/g) ?? [];
  if (tokens.join('') !== d.replaceAll(' ', '')) return;
  let command = '';
  let pair: number[] = [];
  let [x, y, startX, startY] = [0, 0, 0, 0];
  const box: Box = [Infinity, Infinity, -Infinity, -Infinity];
  for (const token of tokens) {
    if (/[Mlz]/.test(token)) {
      if (pair.length || (!command && token !== 'M')) return;
      command = token;
      if (token === 'z') [x, y] = [startX, startY];
      continue;
    }
    if (command === 'z') return;
    pair.push(Number(token));
    if (pair.length < 2) continue;
    const [a, b] = pair;
    pair = [];
    if (command === 'M') {
      [x, y, startX, startY] = [a, b, a, b];
      command = 'L';
    } else if (command === 'L') [x, y] = [a, b];
    else [x, y] = [x + a, y + b];
    box.splice(0, 4, Math.min(box[0], x), Math.min(box[1], y), Math.max(box[2], x), Math.max(box[3], y));
  }
  return pair.length || !command ? undefined : box;
}

// The shapes file as the page uses it, or nothing when it isn't one. Each covered state must cover
// some area inside a viewBox with width and height, or it would draw nothing to press. With no
// shapes, no map is drawn, and the list of states under it still starts each state's family.
export function readShapes(value: unknown): StateShapes | undefined {
  if (!value || typeof value !== 'object') return;
  const { viewBox, states } = value as { viewBox?: unknown; states?: unknown };
  if (typeof viewBox !== 'string' || !/^-?\d+(?: -?\d+){3}$/.test(viewBox)) return;
  const [left, top, width, height] = viewBox.split(' ').map(Number);
  if (width <= 0 || height <= 0 || !states || typeof states !== 'object') return;
  const rows: [string, unknown][] = Object.entries(states);
  const valid = rows.every(([code, row]) => {
    if (!/^[A-Z]{2}$/.test(code) || !row || typeof row !== 'object') return false;
    const { name, d } = row as { name?: unknown; d?: unknown };
    if (typeof name !== 'string' || typeof d !== 'string' || !pathData.test(d)) return false;
    const box = pathBox(d);
    if (!box) return false;
    if (!(worksheetStates as readonly string[]).includes(code)) return true;
    const [x0, y0, x1, y1] = [Math.max(box[0], left), Math.max(box[1], top), Math.min(box[2], left + width),
      Math.min(box[3], top + height)];
    return box[2] > box[0] && box[3] > box[1] && x1 > x0 && y1 > y0;
  });
  if (!valid || !worksheetStates.every((state) => rows.some(([code]) => code === state))) return;
  return { viewBox, states: states as StateShapes['states'] };
}

let fetched: Promise<StateShapes | undefined> | undefined;

async function fetchShapes(): Promise<StateShapes | undefined> {
  try {
    const response = await fetch(new URL('us-states.json', document.baseURI), { redirect: 'error' });
    if (response.ok) return readShapes(await response.json());
  } catch {
    // Offline or blocked: no map.
  }
}

// The map drawing only. The worked example lists the same links under it (StateLand.tsx), for the
// keyboard and screen readers, and the list stays when this can't load.
export function StateMap() {
  const [shapes, setShapes] = useState<StateShapes>();
  useEffect(() => {
    let mounted = true;
    // A failed read is forgotten, so the map can load the next time the land opens.
    fetched ??= fetchShapes().then((value) => {
      if (!value) fetched = undefined;
      return value;
    });
    void fetched.then((value) => { if (mounted && value) setShapes(value); });
    return () => { mounted = false; };
  }, []);
  if (!shapes) return null;

  const court = (state: string) => (courtCheckedStates as readonly string[]).includes(state);
  const covered = (state: string) => (worksheetStates as readonly string[]).includes(state);
  // Covered states draw last, Georgia on top, so each one's outline shows in full.
  const order = (state: string) => (court(state) ? 2 : covered(state) ? 1 : 0);
  const shapeRows = Object.entries(shapes.states).sort(([a], [b]) => order(a) - order(b));
  return <svg class="state-map-shapes" viewBox={shapes.viewBox} aria-hidden="true">
    {shapeRows.map(([code, { d }]) => covered(code)
      // Lower case: an SVG element keeps an attribute's case, and only tabindex takes it out of the tab order.
      ? <a key={code} href={startStateHref(code as State)} tabindex={-1} class={court(code) ? 'court' : undefined} data-state={code}>
        <path d={d} />
      </a>
      : <path key={code} d={d} />)}
  </svg>;
}

import { useEffect, useState } from 'preact/hooks';
import { worksheetStates, type State } from '../engine/state-names';
import { courtCheckedStates, startStateHref } from './covered-states';
import './state-map.css';

export type StateShapes = { viewBox: string; states: Record<string, { name: string; d: string }> };

const pathData = /^M[\d .lMz-]+$/;

// The shapes file as the page uses it, or nothing when it isn't one: no map is drawn then, and the
// list of states under it still starts each state's family.
export function readShapes(value: unknown): StateShapes | undefined {
  if (!value || typeof value !== 'object') return;
  const { viewBox, states } = value as { viewBox?: unknown; states?: unknown };
  if (typeof viewBox !== 'string' || !/^-?\d+(?: -?\d+){3}$/.test(viewBox)) return;
  if (!states || typeof states !== 'object') return;
  const rows: [string, unknown][] = Object.entries(states);
  const valid = rows.every(([code, row]) => {
    if (!/^[A-Z]{2}$/.test(code) || !row || typeof row !== 'object') return false;
    const { name, d } = row as { name?: unknown; d?: unknown };
    return typeof name === 'string' && typeof d === 'string' && pathData.test(d);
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

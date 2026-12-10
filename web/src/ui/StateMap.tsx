import { useEffect, useState } from 'preact/hooks';
import { stateNames, worksheetStates, type State } from '../engine/state-names';
import './state-map.css';

// Georgia's engine is checked against court opinions (the court check). The other states are
// checked against their statutes only, as each state card says.
export const courtCheckedStates: readonly State[] = ['GA'];

export type StateShapes = { viewBox: string; states: Record<string, { name: string; d: string }> };

// The family form opens from this link with the state's land already chosen (FamilyEntry.tsx).
export function startStateHref(state: State) {
  return `#/?start=own&state=${state}`;
}

const pathData = /^M[\d .lMz-]+$/;

// The shapes file as the page uses it, or nothing when it isn't one: no map is drawn then, and the
// list of states still starts each state's family.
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

  const court = (state: string) => (courtCheckedStates as readonly string[]).includes(state);
  const covered = (state: string) => (worksheetStates as readonly string[]).includes(state);
  const byName = (states: State[]) => [...states].sort((a, b) => stateNames[a].localeCompare(stateNames[b]));
  const groups = [
    { label: 'Checked against court cases', court: true, states: byName(worksheetStates.filter(court)) },
    { label: 'Statute-checked', court: false, states: byName(worksheetStates.filter((state) => !court(state))) },
  ].filter(({ states }) => states.length);
  // Covered states draw last, Georgia on top, so each one's outline shows in full.
  const order = (state: string) => (court(state) ? 2 : covered(state) ? 1 : 0);
  const shapeRows = shapes ? Object.entries(shapes.states).sort(([a], [b]) => order(a) - order(b)) : [];

  // The map is for pointing. The list under it is the same links for the keyboard and screen
  // readers, and it stays when the map can't load.
  return <section class="state-map" data-state-map>
    <h2>States covered</h2>
    <p>Choose a state to start a family there.</p>
    {shapes && <svg class="state-map-shapes" viewBox={shapes.viewBox} aria-hidden="true">
      {shapeRows.map(([code, { d }]) => covered(code)
        // Lower case: an SVG element keeps an attribute's case, and only tabindex takes it out of the tab order.
        ? <a key={code} href={startStateHref(code as State)} tabindex={-1} class={court(code) ? 'court' : undefined} data-state={code}>
          <path d={d} />
        </a>
        : <path key={code} d={d} />)}
    </svg>}
    <div class="state-map-key">
      {groups.map(({ label, court: checked, states }) => <div key={label}>
        <h3><span class={`state-map-swatch${checked ? ' court' : ''}`} aria-hidden="true" />{label}</h3>
        <ul>{states.map((state) => <li key={state}>
          <a class="text-target" href={startStateHref(state)} aria-label={`Start a family in ${stateNames[state]}`}>{stateNames[state]}</a>
        </li>)}</ul>
      </div>)}
    </div>
  </section>;
}

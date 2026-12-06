import store from '../evidence/store.json';
import { goTo } from './router';

const storeLabel = `Store ${store.sha256.slice(0, 12)}`;

export type EngineStatus =
  | { state: 'checking' | 'did-not-verify' | 'did-not-start' }
  | { state: 'verified'; version: string; queryMs: number; offline: boolean };

export function EngineCell({ status, applyUpdate }: { status: EngineStatus; applyUpdate?: () => void }) {
  let label = 'Checking in this tab';
  if (status.state === 'verified') {
    label = `Relate ${status.version} · Verified in this tab · ${status.queryMs.toFixed(1)} ms${status.offline ? ' · Offline' : ''}`;
  } else if (status.state === 'did-not-verify') label = 'Did not verify';
  else if (status.state === 'did-not-start') label = 'Engine did not start';
  const text = <span role="status">{label}</span>;
  return <>
    {status.state === 'verified'
      ? <button type="button" class="engine-open" aria-label={`${label} ${storeLabel}, open Under the hood in For judges`}
        onClick={() => goTo('#/judge?section=under-the-hood')}>
        {/* The space keeps the visible text a match for the spoken name (WCAG 2.5.3). The arrow
            marks it as a way to another page, as the menu's arrows do. */}
        {text}<span class="engine-arrow" aria-hidden="true">{'\u00a0→'}</span>{' '}<small class="engine-source">{storeLabel}</small>
      </button>
      : text}
    {applyUpdate && <button type="button" onClick={applyUpdate}>Update ready</button>}
  </>;
}

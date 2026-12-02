import store from '../evidence/store.json';
import { goTo } from './router';

export type EngineStatus =
  | { state: 'checking' | 'did-not-verify' | 'did-not-start' }
  | { state: 'verified'; version: string; queryMs: number; offline: boolean };

export function EngineCell({ status, applyUpdate }: { status: EngineStatus; applyUpdate?: () => void }) {
  let label = 'Checking in this tab';
  if (status.state === 'verified') {
    label = `Relate ${status.version} · Verified in this tab · ${status.queryMs.toFixed(1)} ms${status.offline ? ' · Offline' : ''}`;
  } else if (status.state === 'did-not-verify') label = 'Did not verify';
  else if (status.state === 'did-not-start') label = 'Engine did not start';
  const text = <span id="engine-verification" role="status">{label}</span>;
  return <>
    {status.state === 'verified'
      ? <button type="button" class="engine-open" aria-labelledby="engine-verification engine-store"
        aria-description="Open build details"
        onClick={() => goTo('#/judge?section=under-the-hood')}>
        {text}<small id="engine-store" class="engine-source">Store {store.sha256.slice(0, 12)}</small>
      </button>
      : text}
    {applyUpdate && <button type="button" onClick={applyUpdate}>Update ready</button>}
  </>;
}

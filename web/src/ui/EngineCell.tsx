export type EngineStatus =
  | { state: 'checking' | 'did-not-verify' | 'did-not-start' }
  | { state: 'verified'; version: string; queryMs: number; offline: boolean };

export function EngineCell({ status, applyUpdate }: { status: EngineStatus; applyUpdate?: () => void }) {
  let label = 'Checking in this tab';
  if (status.state === 'verified') {
    label = `Relate ${status.version} · Verified in this tab · ${status.queryMs.toFixed(1)} ms${status.offline ? ' · Offline' : ''}`;
  } else if (status.state === 'did-not-verify') label = 'Did not verify';
  else if (status.state === 'did-not-start') label = 'Engine did not start';
  return <>
    <span role="status">{label}</span>
    {applyUpdate && <button type="button" onClick={applyUpdate}>Update ready</button>}
  </>;
}

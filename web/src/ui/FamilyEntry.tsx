import { useCallback, useLayoutEffect, useState } from 'preact/hooks';
import type { FamilyExport } from '../engine/export-types';
import type { Snapshot, WorkerRequest, WorkerResponse } from '../engine/protocol';
import { Land } from './Land';
import { OwnFamilyForm } from './OwnFamilyForm';
import { goTo, useRoute } from './router';

export function FamilyEntry({ family, initial, send, onRead, onError }: {
  family: FamilyExport; initial: Snapshot;
  send: (request: WorkerRequest) => Promise<WorkerResponse>;
  onRead: (value: Snapshot) => void; onError: () => void;
}) {
  const { view } = useRoute(false);
  const [entering, setEntering] = useState(false);
  const [own, setOwn] = useState<Extract<WorkerResponse, { kind: 'own_view' }>>();
  const formVisible = entering && view === '/';
  const ownVisible = !!own && (view === '/' || view === '/worksheet');

  function clearOwn() {
    setOwn(undefined);
    void send({ kind: 'own_clear' }).catch(onError);
  }

  function startOwn() {
    clearOwn();
    setEntering(true);
    goTo('#/');
    window.scrollTo(0, 0);
  }

  function court() {
    clearOwn();
    setEntering(false);
    goTo('#/');
    window.scrollTo(0, 0);
    requestAnimationFrame(() => document.querySelector<HTMLElement>('#land h1')?.focus({ preventScroll: true }));
  }

  const ownSend = useCallback(async (request: WorkerRequest) => {
    if (request.kind !== 'holdings') throw new Error('The private result only reads holdings.');
    const response = await send({ kind: 'own_view', asof: request.asof });
    return response.kind === 'own_view' ? response.snapshot : response;
  }, [send]);

  useLayoutEffect(() => {
    if (own && view === '/') {
      window.scrollTo(0, 0);
      document.querySelector<HTMLElement>('#land h1')?.focus({ preventScroll: true });
    }
  }, [own]);

  return <>
    <Land family={family} initial={initial} send={send} onRead={onRead} onError={onError}
      hidden={formVisible || ownVisible} startOwn={startOwn} />
    {entering && <div hidden={!formVisible}>
      <OwnFamilyForm send={send} cancel={court} show={(result) => {
        setOwn(result);
        setEntering(false);
        onRead(result.snapshot);
      }} />
    </div>}
    {own && <Land key="private-family" family={{ title: 'Your family', relate_version: family.relate_version,
      facts: own.facts, deaths: own.deaths }} initial={own.snapshot} hidden={!ownVisible}
      send={ownSend} onRead={onRead} onError={onError} startOwn={startOwn}
      privateFamily={{ sha256: own.sha256, openCourt: court }} />}
  </>;
}

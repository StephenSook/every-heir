import { useCallback, useLayoutEffect, useState } from 'preact/hooks';
import type { FamilyExport } from '../engine/export-types';
import type { Snapshot, WorkerRequest, WorkerResponse } from '../engine/protocol';
import { reedFamilyId } from '../engine/verify';
import { restoreFocusLater } from './focus';
import { Land } from './Land';
import { OwnFamilyForm } from './OwnFamilyForm';
import { familyRoute, goTo, useRoute } from './router';

type OwnView = Extract<WorkerResponse, { kind: 'own_view' }>;

export function FamilyEntry({ family, exportSha256, initial, send, onRead, onError }: {
  family: FamilyExport;
  // The SHA-256 of the court family's export file, as the build receipt names it and the page checked.
  exportSha256: string;
  initial: Snapshot;
  send: (request: WorkerRequest) => Promise<WorkerResponse>;
  onRead: (value: Snapshot) => void; onError: () => void;
}) {
  const { path, params, view } = useRoute(false);
  const routeFamilyId = family.family_id === reedFamilyId ? undefined : family.family_id;
  const landHref = familyRoute('/', routeFamilyId);
  const startFromLink = path === '/' && params.get('start') === 'own';
  const [entering, setEntering] = useState<'manual' | 'link'>();
  const [own, setOwn] = useState<{ revision: number; result: OwnView }>();
  // A link to a court owner's paths shows the court family's land. A family being entered, or one
  // entered earlier, stays and shows again on the next visit to the land.
  const courtOwner = path.startsWith('/owner/');
  const formVisible = !!entering && view === '/' && !courtOwner;
  const ownVisible = !!own && (view === '/' || view === '/worksheet') && !courtOwner;

  // A family typed in earlier leaves the screen and the worker before another one starts, so
  // nobody sees the last family's owners behind the next one.
  const clearOwn = useCallback(() => {
    setOwn(undefined);
    void send({ kind: 'own_clear' }).catch(onError);
  }, [send, onError]);

  useLayoutEffect(() => {
    if (startFromLink) {
      if (entering) document.querySelector<HTMLElement>('#land .own-family > h1')?.focus();
      else {
        if (own) clearOwn();
        setEntering('link');
      }
      history.replaceState(history.state, '', landHref);
      // replaceState does not fire the event our hash router listens for.
      window.dispatchEvent(new HashChangeEvent('hashchange'));
    } else if (entering === 'link' && view !== '/') {
      setEntering(undefined);
      void send({ kind: 'own_discard' }).catch(onError);
    }
  }, [startFromLink, entering, view, landHref, send, onError, own, clearOwn]);

  function startOwn() {
    if (own) clearOwn();
    setEntering('manual');
    goTo(landHref);
    window.scrollTo(0, 0);
  }

  function closeEntry() {
    setEntering(undefined);
    goTo(landHref);
    window.scrollTo(0, 0);
    restoreFocusLater(() => document.querySelector<HTMLElement>('#land h1'));
  }

  function court() {
    clearOwn();
    closeEntry();
  }

  const ownSend = useCallback(async (request: WorkerRequest) => {
    if (request.kind === 'hood') return send({ ...request, privateFamily: true });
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
      hidden={formVisible || ownVisible} startOwn={startOwn} routeFamilyId={routeFamilyId} exportSha256={exportSha256} />
    {entering && <div hidden={!formVisible}>
      <OwnFamilyForm courtFacts={routeFamilyId ? undefined : family.facts}
        send={send} cancel={court}
        onDraftInput={entering === 'link' ? () => setEntering('manual') : undefined} show={(result) => {
        setOwn((previous) => ({ result, revision: (previous?.revision ?? 0) + 1 }));
        setEntering(undefined);
        onRead(result.snapshot);
      }} />
    </div>}
    {own && <Land key={own.revision} family={{ title: 'Your family', relate_version: family.relate_version,
      facts: own.result.facts, deaths: own.result.deaths }} initial={own.result.snapshot} hidden={!ownVisible}
      send={ownSend} onRead={onRead} onError={onError} startOwn={entering ? undefined : startOwn} routeFamilyId={routeFamilyId}
      privateFamily={{ sha256: own.result.sha256, openCourt: entering ? undefined : court }} />}
  </>;
}

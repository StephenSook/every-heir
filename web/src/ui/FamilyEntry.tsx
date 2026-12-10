import { useCallback, useEffect, useLayoutEffect, useState } from 'preact/hooks';
import type { EditChange } from '../engine/edit-facts';
import type { FamilyExport } from '../engine/export-types';
import type { Snapshot, WorkerRequest, WorkerResponse } from '../engine/protocol';
import type { StateFamily, StateWorksheet } from '../engine/state-worksheet';
import { worksheetStates, type State } from '../engine/state-names';
import { reedFamilyId } from '../engine/verify';
import type { FamilyFileValues } from './family-file';
import { restoreFocusLater } from './focus';
import { Land } from './Land';
import { OwnFamilyForm } from './OwnFamilyForm';
import { StateLand } from './StateLand';
import { familyRoute, goTo, useRoute } from './router';

type OwnView = Extract<WorkerResponse, { kind: 'own_view' }>;

export type RestoredEdit = Pick<Extract<WorkerResponse, { kind: 'edited' | 'undone' }>, 'facts' | 'deaths'> & { edits: EditChange[][] };

export function FamilyEntry({ family, exportSha256, initial, send, restoredEdit, sharedOwn, onRead, onError }: {
  family: FamilyExport;
  // The SHA-256 of the court family's export file, as the build receipt names it and the page checked.
  exportSha256: string;
  initial: Snapshot;
  send: (request: WorkerRequest) => Promise<WorkerResponse>;
  // A family opened from a copied link: a court family's edits, or a typed family and its date.
  restoredEdit?: RestoredEdit;
  sharedOwn?: { values: FamilyFileValues; asof: string };
  onRead: (value: Snapshot) => void; onError: () => void;
}) {
  const { path, params, view } = useRoute(false);
  const routeFamilyId = family.family_id === reedFamilyId ? undefined : family.family_id;
  const landHref = familyRoute('/', routeFamilyId);
  const startFromLink = path === '/' && params.get('start') === 'own';
  // A state on the worked example's map opens the form with that state's land chosen.
  const linkState = worksheetStates.find((state) => state === params.get('state'));
  const exampleVisible = path === '/' && params.get('example') === 'ga-fl-shared-child' && worksheetStates.includes('FL');
  const [entering, setEntering] = useState<{
    from: 'manual' | 'link' | 'shared'; initialValues?: FamilyFileValues; asof?: string; state?: State;
  } | undefined>(
    () => sharedOwn ? { from: 'shared', initialValues: sharedOwn.values, asof: sharedOwn.asof } : undefined);
  const [own, setOwn] = useState<{ revision: number; result: OwnView; values: FamilyFileValues }>();
  const [stateOwn, setStateOwn] = useState<{ result: StateWorksheet; family: StateFamily; values: FamilyFileValues }>();
  const [example, setExample] = useState<{ result: StateWorksheet; family: StateFamily; basis: string } | 'failed'>();
  // The worked example shares the land's address. A draft or a family entered earlier stays hidden
  // under it while it opens, until the example clears it.
  const formVisible = !!entering && !exampleVisible && view === '/';
  const ownVisible = !!own && !exampleVisible && (view === '/' || view === '/worksheet');
  const stateVisible = !!stateOwn && !exampleVisible && (view === '/' || view === '/worksheet');

  // A family typed in earlier leaves the screen and the worker before another one starts, so
  // nobody sees the last family's owners behind the next one.
  const clearOwn = useCallback(() => {
    setOwn(undefined);
    setStateOwn(undefined);
    void send({ kind: 'own_clear' }).catch(onError);
  }, [send, onError]);

  useEffect(() => {
    if (!exampleVisible) return;
    let active = true;
    setEntering(undefined);
    clearOwn();
    void import('./worked-state-example').then(async ({ workedStateExample }) => {
      const { family, asof, basis } = workedStateExample();
      if (!active) return;
      const reply = await send({ kind: 'state_worksheet', family, asof });
      if (active) setExample(reply.kind === 'state_worksheet' ? { result: reply.worksheet, family, basis } : 'failed');
    }).catch(() => { if (active) setExample('failed'); });
    return () => {
      active = false;
      setExample(undefined);
    };
  }, [exampleVisible, send, clearOwn]);

  useLayoutEffect(() => {
    if (startFromLink) {
      if (entering) document.querySelector<HTMLElement>('#land .own-family > h1')?.focus();
      else {
        if (own || stateOwn) clearOwn();
        setEntering({ from: 'link', state: linkState });
      }
      history.replaceState(history.state, '', landHref);
      // replaceState does not fire the event our hash router listens for.
      window.dispatchEvent(new HashChangeEvent('hashchange'));
    } else if (entering?.from === 'link' && view !== '/') {
      setEntering(undefined);
      void send({ kind: 'own_discard' }).catch(onError);
    }
  }, [startFromLink, linkState, entering, view, landHref, send, onError, own, stateOwn, clearOwn]);

  function openEntry(initialValues?: FamilyFileValues) {
    if (own || stateOwn) clearOwn();
    setEntering({ from: 'manual', initialValues });
    goTo(landHref);
    window.scrollTo(0, 0);
  }

  const startOwn = () => openEntry();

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

  // The header's Land link points at the land's own address, which the form also shows at, so a
  // click on it changed nothing. On the form it goes back to the court family's land, as the form's
  // own Land and Back to court family do, and like them it waits while the form is working.
  useEffect(() => {
    if (!formVisible) return;
    function leave(event: MouseEvent) {
      const link = event.target instanceof Element ? event.target.closest('.site-header nav a.land-link') : null;
      if (!link || link.getAttribute('href') !== '#/' || event.button !== 0
        || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
      // While busy, nothing: following the link would load the Reed family under the form's work.
      event.preventDefault();
      if (document.querySelector('#land .own-family[data-busy]')) return;
      court();
      // Focus is on the header link, so closeEntry's restore leaves it there: the land opens with
      // its heading focused, as any other view does.
      requestAnimationFrame(() => document.querySelector<HTMLElement>('#land h1')?.focus({ preventScroll: true }));
    }
    document.addEventListener('click', leave);
    return () => document.removeEventListener('click', leave);
  });

  const ownSend = useCallback(async (request: WorkerRequest) => {
    if (request.kind === 'hood' || request.kind === 'left_out') return send({ ...request, privateFamily: true });
    if (request.kind === 'rule_eras') return send(request);
    if ((request.kind === 'what_if' || request.kind === 'what_if_era') && request.privateFamily) return send(request);
    if (request.kind !== 'holdings') throw new Error('The private result cannot send this request.');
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
      hidden={formVisible || ownVisible || stateVisible || exampleVisible} startOwn={startOwn} routeFamilyId={routeFamilyId} exportSha256={exportSha256}
      restoredEdit={restoredEdit} />
    {entering && <div hidden={!formVisible}>
      <OwnFamilyForm courtFacts={routeFamilyId ? undefined : family.facts}
        initialValues={entering.initialValues} initialState={entering.state} restoreAsOf={entering.asof} send={send} cancel={court}
        onDraftInput={entering.from === 'link' ? () => setEntering({ from: 'manual' }) : undefined}
        showStates={(result, family, values) => {
          setStateOwn({ result, family, values });
          setEntering(undefined);
          void send({ kind: 'own_discard' }).catch(onError);
        }} show={(result, values) => {
          setOwn((previous) => ({ result, values, revision: (previous?.revision ?? 0) + 1 }));
          setEntering(undefined);
          // The land opens at its top, as the state land does. Work out shares sits at the foot of
          // a long form, so the page would otherwise open part way down the land.
          window.scrollTo(0, 0);
          onRead(result.snapshot);
        }} />
    </div>}
    {own && <Land key={own.revision} family={{ title: 'Your family', relate_version: family.relate_version,
      facts: own.result.facts, deaths: own.result.deaths, refusal_quotes: own.result.refusal_quotes }} initial={own.result.snapshot} hidden={!ownVisible}
      send={ownSend} onRead={onRead} onError={onError} startOwn={entering ? undefined : startOwn} routeFamilyId={routeFamilyId}
      privateFamily={{ sha256: own.result.sha256, values: own.values, openCourt: entering ? undefined : court,
        changeFamily: entering ? undefined : () => openEntry(own.values) }} />}
    {stateOwn && <StateLand initial={stateOwn.result} family={stateOwn.family} send={send} hidden={!stateVisible} view={view}
      openCourt={court} changeFamily={() => openEntry(stateOwn.values)} />}
    {exampleVisible && (example && example !== 'failed'
      ? <StateLand initial={example.result} family={example.family} send={send} hidden={false} view={view} openCourt={court} worked={example.basis} />
      : example === 'failed' ? <p role="alert">The worked example could not open. <a href="#/judge">Back to For judges</a></p>
        : <p role="status">Opening the worked example.</p>)}
  </>;
}

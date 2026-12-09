import { signal } from '@preact/signals';
// The prerendered bar's column widths (plugins/prerender.ts), linked from the built index.html.
import 'virtual:prerender-land.css';
import { render } from 'preact';
import { connectWorker } from './engine/client';
import { liveRelateVersion } from './engine/live-version';
import { originalHoldingsDate, type Snapshot, type WorkerResponse } from './engine/protocol';
import { expectedHoldings, holdingsMatch, recordedDeathsMatch, reedFamilyId, verifiedAssets, type EngineDownload } from './engine/verify';
import { startOffline } from './sw';
import { EngineCell, type EngineStatus } from './ui/EngineCell';
import { answerText } from './ui/answer';
import { FamilyEntry } from './ui/FamilyEntry';
import { isDate } from './ui/family-file';
import { badFamilyLink, decodeFamilyLink, FamilyLinkError, otherRecordLink, type FamilyLink, type FamilyLinkData } from './ui/family-link';
import { HonestLoader, type LoaderSteps } from './ui/HonestLoader';
import { linkedDateFits } from './ui/land-dates';
import { readRoute, startHeaderNavigation } from './ui/router';
import { UnknownFamily } from './ui/UnknownFamily';

startHeaderNavigation();

const cell = document.getElementById('engine-status');
const land = document.getElementById('land');
const loader = document.getElementById('loader-root');
if (!cell || !land || !loader) throw new Error('The page is missing a required region.');
const engineCell = cell;
const loaderRoot = loader;
const landRoot = land;
const builtReedHeadline = landRoot.querySelector('h1')?.textContent;

// The prerendered page is Reed's plain land on its latest date. Until the app takes over it shows
// only on that route: as soon as this script runs, and on every route change, it is taken down for
// any other page, family, date, owner or start, and put back on return, so it never stands in for
// a page it is not, even when the engine never starts. Only family, asof, start and a family link
// (share) change the land.
const prerenderedAsof = landRoot.querySelector('time')?.getAttribute('datetime');
const prerendered = [...landRoot.childNodes].map((node) => node.cloneNode(true));
function prerenderFits(hash: string) {
  const { path, params } = readRoute(hash);
  return (path === '/' || path === '') && !params.has('start') && !params.has('share')
    && (params.get('family') ?? reedFamilyId) === reedFamilyId
    && (params.get('asof') ?? prerenderedAsof) === prerenderedAsof;
}
function syncPrerender() {
  if (!landRoot.hasAttribute('data-prerendered')) return;
  const fits = prerenderFits(location.hash);
  if (fits === landRoot.hasChildNodes()) return;
  landRoot.replaceChildren(...(fits ? prerendered.map((node) => node.cloneNode(true)) : []));
}
syncPrerender();
addEventListener('hashchange', syncPrerender);

// The app takes the land over from the prerendered page. Focus inside it (the court chip, say)
// moves to the new page's heading instead of being dropped with the old copy.
function takeOverLand() {
  const focused = landRoot.contains(document.activeElement);
  landRoot.removeAttribute('data-prerendered');
  landRoot.replaceChildren();
  return () => { if (focused) landRoot.querySelector<HTMLElement>('h1')?.focus({ preventScroll: true }); };
}

const status = signal<EngineStatus | undefined>({ state: 'checking' });
const applyUpdate = signal<(() => void) | undefined>(undefined);

function HeaderStatus() {
  const current = status.value;
  return current && <EngineCell status={current} applyUpdate={applyUpdate.value} />;
}
render(<HeaderStatus />, cell);

const visitKey = 'every-heir-tab-verified';
const reducedMotion = matchMedia('(prefers-reduced-motion: reduce)');
let showIntro = !reducedMotion.matches;
try {
  showIntro &&= sessionStorage.getItem(visitKey) === null;
} catch {
  // The page can still verify when the browser blocks storage.
}
if (showIntro && (readRoute(location.hash).params.get('family') ?? reedFamilyId) === reedFamilyId) {
  landRoot.querySelector('h1')?.animate([
    { transform: 'translateY(8px)', clipPath: 'inset(0 0 32% 0)' },
    { transform: 'none', clipPath: 'inset(0)' },
  ], { duration: 900, easing: 'cubic-bezier(0.16, 1, 0.3, 1)' });
}

const steps: LoaderSteps = {};
const removeLoader = () => render(null, loaderRoot);
function updateLoader(step: LoaderSteps, dock = false) {
  if (!showIntro || reducedMotion.matches) return;
  Object.assign(steps, step);
  render(<HonestLoader steps={steps} dock={dock} target={engineCell} done={removeLoader} />, loaderRoot);
}
reducedMotion.addEventListener('change', () => {
  if (!reducedMotion.matches) return;
  showIntro = false;
  removeLoader();
  for (const animation of landRoot.querySelector('h1')?.getAnimations() ?? []) animation.cancel();
});

let offlineSetup: Promise<void> | undefined;
function setConnection() {
  const current = status.value;
  if (current?.state === 'verified') status.value = { ...current, offline: !navigator.onLine };
}
window.addEventListener('online', setConnection);
window.addEventListener('offline', setConnection);

// link: the copied family link this load imports. The page never writes a family into the address
// bar, and it takes an opened link out of it at once (syncFamily), so the family lives in this tab's
// memory only.
type FamilyLoad = { id: string; link?: FamilyLink; downloads: AbortController; engine?: ReturnType<typeof connectWorker> };
let active: FamilyLoad | undefined;

// Which import each history entry belongs to. An entry this tab makes, or first meets, is stamped
// with the family link imported here at that moment ('' for none). Back or Forward to an entry with
// another stamp crosses the import's edge, so the imported family goes and the court family opens as
// the record has it. The ids are new for every import, so an entry from before a reload never matches.
let currentImport = '';
function entryImport(): string | undefined {
  const stamp = (history.state as { everyHeirImport?: unknown } | null)?.everyHeirImport;
  return typeof stamp === 'string' ? stamp : undefined;
}
function stampEntry(importId: string, hash = location.hash) {
  history.replaceState({ ...(history.state ?? {}), everyHeirImport: importId }, '', hash);
}

// The land's address for a court family, with a date for the land to open on (Land checks it
// against the family's own dates, as it does any linked date).
function landAddress(id: string, asof?: string) {
  const params = new URLSearchParams();
  if (id !== reedFamilyId) params.set('family', id);
  if (asof) params.set('asof', asof);
  return `#/${params.size ? `?${params}` : ''}`;
}

// A link that does not decode, names another family, or whose edits no longer replay shows a plain
// refusal and a way back to the land, never a half-built family. So does a link the engine never
// started for.
function refuseFamilyLink(load: FamilyLoad, message: string, after?: EngineStatus) {
  if (load !== active) return;
  load.engine?.close();
  active = undefined;
  status.value = after;
  removeLoader();
  const refocus = takeOverLand();
  const land = landAddress(load.id);
  render(<article class="record-page">
    <h1 tabIndex={-1}>Family link</h1>
    <p role="alert">{message}</p>
    {/* The address is already the land's, so following the link would change nothing: load it here. */}
    <p><a class="text-target" href={land} onClick={(event) => {
      event.preventDefault();
      stampEntry('', land);
      handledStep = currentStep();
      openFamily(load.id);
    }}>Back to land</a></p>
  </article>, landRoot);
  refocus();
}

// The engine download, shown from its first byte. The first visit shows it in the intro loader. A
// repeat visit or reduced motion has no intro, so the download shows only if it is still running
// after a second, without the dock, and goes when the download ends.
function engineDownload(load: FamilyLoad) {
  let shown: { received: number; total: number } | undefined;
  let slow = false;
  const renderSlow = () => {
    if (load === active && slow && shown && !showIntro) {
      render(<HonestLoader steps={{ download: shown }} dock={false} target={engineCell} done={removeLoader} />, loaderRoot);
    }
  };
  const timer = showIntro ? undefined : window.setTimeout(() => { slow = true; renderSlow(); }, 1000);
  const end = () => {
    window.clearTimeout(timer);
    if (slow && !showIntro && load === active) removeLoader();
  };
  const progress: EngineDownload = (received, total) => {
    if (load !== active) return;
    // Render again only when the tenth of a megabyte on screen changes.
    const same = shown && Math.floor(shown.received / 100_000) === Math.floor(received / 100_000);
    shown = { received, total };
    // A repeat visit's loader goes when the engine has arrived, not when the family file has.
    if (received === total && !showIntro) return end();
    if (same) return;
    if (showIntro) updateLoader({ download: shown });
    else renderSlow();
  };
  return { progress, end };
}

async function start(load: FamilyLoad) {
  const link = load.link;
  let shared: FamilyLinkData | undefined;
  if (link) {
    try {
      shared = await decodeFamilyLink(link.token);
      if (!isDate(link.asof) || shared.kind === 'edited' && shared.familyId !== load.id) throw new FamilyLinkError(badFamilyLink);
    } catch (error) {
      refuseFamilyLink(load, error instanceof FamilyLinkError ? error.message : badFamilyLink);
      return;
    }
    if (load !== active) return;
  }
  const download = engineDownload(load);
  try {
    const sha = document.querySelector<HTMLMetaElement>('meta[name="every-heir-build"]')?.content ?? '';
    const assets = await verifiedAssets(document.baseURI, sha, load.id, download.progress, load.downloads.signal)
      .finally(download.end);
    if (load !== active) return;
    if (!assets) {
      status.value = undefined;
      render(<UnknownFamily id={load.id} />, landRoot);
      return;
    }
    const { family, source, wasm, sha256: exportSha256 } = assets;
    // Edits replay only on the court record they were made on, which this build verified by its hash.
    if (shared?.kind === 'edited' && shared.exportSha256 !== exportSha256) throw new FamilyLinkError(otherRecordLink);
    offlineSetup ??= startOffline((apply) => { applyUpdate.value = apply; });
    // A runaway Ask query ends this worker, and the client starts another from the same file.
    const makeWorker = () => new Worker(new URL('./engine/relate.worker.ts', import.meta.url), { type: 'module' });
    const engine = connectWorker(makeWorker(), { restart: makeWorker });
    load.engine = engine;
    const ready = await engine.send({ kind: 'init', wasm });
    if (ready.kind !== 'ready') {
      if (link) return refuseFamilyLink(load, 'The engine did not start, so this family link could not be opened.',
        { state: 'did-not-start' });
      status.value = { state: 'did-not-start' };
      removeLoader();
      engine.close();
      return;
    }
    updateLoader({ engineBytes: ready.wasmBytes });
    if (ready.version !== family.relate_version) throw new Error('Relate returned a different version.');
    liveRelateVersion.value = ready.version;
    const loaded = await engine.send({ kind: 'load_family', export: source });
    if (loaded.kind !== 'loaded' || loaded.familyId !== family.family_id) throw new Error('Family did not load.');
    const replay = await engine.send({ kind: 'replay' });
    if (replay.kind !== 'replayed') throw new Error('The family did not replay.');
    // The graph must hold the settlements the export records, as read back from its store; the land
    // then shows that read-back, so each death's receipt is what the graph holds.
    if (!recordedDeathsMatch(replay.deaths, family.deaths)) throw new Error('The graph did not hold the recorded settlements.');
    updateLoader({ deaths: replay.deaths.length });
    let latest: Snapshot | undefined;
    for (const asof of Object.keys(family.expected).sort()) {
      const result = await engine.send({ kind: 'holdings', asof });
      if (result.kind !== 'holdings' || result.asof !== asof || !holdingsMatch(result.rows, expectedHoldings(family, asof))) {
        throw new Error(`Holdings did not match the export for ${asof}.`);
      }
      latest = result;
    }
    if (load.id === reedFamilyId && (!latest || builtReedHeadline !== answerText(latest.rows))) {
      throw new Error('The built headline did not match replay.');
    }
    if (!latest) {
      if (replay.deaths.some(({ settled }) => settled)) throw new Error('Settled family has no recorded snapshots.');
      const original = await engine.send({ kind: 'holdings', asof: originalHoldingsDate });
      if (original.kind !== 'holdings' || original.asof !== originalHoldingsDate) {
        throw new Error('The original holdings did not load.');
      }
      latest = original;
    }
    let restoredEdit: Extract<WorkerResponse, { kind: 'edited' | 'undone' }> | undefined;
    if (shared?.kind === 'edited' && link) {
      // Replay each successful edit in its original batch. One batch can settle a death for the next.
      for (const changes of shared.edits) {
        const result = await engine.send({ kind: 'edit', changes });
        if (result.kind !== 'edited') throw new Error(badFamilyLink);
        restoredEdit = result;
      }
      // The link's one date, checked against the edited family's own dates as the land checks a
      // linked date, and read before the land shows, so no other date's shares show first. A date the
      // land can't show is dropped, and it opens on the latest recorded date. A second date in the
      // link went with the rest of the link.
      const dated = !!restoredEdit && linkedDateFits(restoredEdit.facts, restoredEdit.deaths, link.asof);
      const snapshot = await engine.send({ kind: 'holdings', asof: dated ? link.asof : latest.asof });
      if (snapshot.kind !== 'holdings') throw new Error(badFamilyLink);
      latest = snapshot;
      // The date stays in the address as the land's own date, so the land marks the replay's start.
      if (dated && load === active && location.hash === landAddress(load.id)) {
        history.replaceState(history.state, '', landAddress(load.id, link.asof));
      }
    }
    updateLoader({ shares: latest.rows.length });
    // Load the disclosure font before announcing a quiet, verified tab.
    await Promise.all([offlineSetup, document.fonts.load('600 16px Phudu')]);
    if (load !== active) return;
    const client = engine;
    let pending: Promise<unknown> = Promise.resolve();
    const send: typeof client.send = (request) => {
      // Stop goes straight to the client, because the query it stops is still at the head of the queue.
      if (request.kind === 'ask_stop') return client.send(request);
      const reply = pending.then(() => client.send(request));
      pending = reply.catch(() => undefined);
      return reply;
    };
    const showVerified = ({ queryMs }: { queryMs: number }) => {
      if (load === active) status.value = { state: 'verified', version: ready.version, queryMs, offline: !navigator.onLine };
    };
    const refocus = takeOverLand();
    const restored = shared?.kind === 'edited' && restoredEdit ? { ...restoredEdit, edits: shared.edits } : undefined;
    render(<FamilyEntry family={{ ...family, deaths: replay.deaths }} exportSha256={exportSha256} initial={latest} send={send}
      restoredEdit={restored} sharedOwn={shared?.kind === 'own' && link ? { values: shared.values, asof: link.asof } : undefined}
      onRead={showVerified} onError={() => {
        if (load === active) status.value = { state: 'did-not-verify' };
      }} />, landRoot);
    refocus();
    showVerified(latest);
    updateLoader({}, true);
    try {
      sessionStorage.setItem(visitKey, '1');
    } catch {
      // Verification does not depend on storage.
    }
  } catch (error) {
    if (load !== active) return;
    if (link) {
      refuseFamilyLink(load, error instanceof FamilyLinkError ? error.message : badFamilyLink);
      return;
    }
    removeLoader();
    load.engine?.close();
    status.value = { state: 'did-not-verify' };
  }
}

function routeFamily() {
  const { params, view } = readRoute(location.hash);
  const token = params.get('share');
  const link = token === null ? undefined : { token, asof: params.get('shareDate') ?? '' };
  // A judge link names its family only when it opens Ask the graph from another court family's path.
  const id = link || view === '/' || view === '/worksheet' || view === '/judge' && params.has('family')
    ? params.get('family') ?? reedFamilyId
    : active?.engine ? active.id : reedFamilyId;
  return { id, link };
}

// One step of history, by its address and its entry's stamp. A fragment step fires popstate and then,
// a task later, hashchange. By then an import may already be refused, so the second event must not
// count as another step.
let handledStep = '';
const currentStep = () => JSON.stringify([location.href, entryImport() ?? null]);

function syncFamily() {
  if (currentStep() === handledStep) return;
  try {
    followStep();
  } finally {
    handledStep = currentStep();
  }
}

function followStep() {
  const { id, link } = routeFamily();
  // An opened link is an import, not a place. The address goes back to the land at once, so the
  // family stays in this tab's memory only, and every time a link is opened it is a fresh import of
  // that link alone.
  if (link) {
    const importId = `${Date.now()}-${Math.random()}`;
    stampEntry(importId, landAddress(id));
    return openFamily(id, link, importId);
  }
  const stamp = entryImport();
  // An entry this navigation just made belongs to what the tab shows now.
  if (stamp === undefined) stampEntry(currentImport);
  // Back or Forward across the import's edge: the imported family goes.
  else if (currentImport && stamp !== currentImport) return openFamily(id);
  // Moving between pages keeps the family in the tab.
  if (id !== active?.id) openFamily(id);
}

function openFamily(id: string, link?: FamilyLink, importId = '') {
  if (active) {
    showIntro = false;
    removeLoader();
    active.downloads.abort();
    active.engine?.close();
    window.scrollTo(0, 0);
  }
  // A refused link left its own page in the land, with no load behind it: clear that too.
  if (active || id !== reedFamilyId || !landRoot.hasAttribute('data-prerendered')) {
    render(null, landRoot);
    landRoot.removeAttribute('data-prerendered');
    landRoot.replaceChildren();
  }
  status.value = { state: 'checking' };
  currentImport = importId;
  active = { id, link, downloads: new AbortController() };
  void start(active);
}

// A fragment change fires hashchange, and Back or Forward between entries with the same address
// fires popstate only, so both are watched. Each handles a step once: the second sees it done.
window.addEventListener('hashchange', syncFamily);
window.addEventListener('popstate', syncFamily);
// A page the browser kept in its back-forward cache comes back as it was left. An imported family
// goes then too, as it does when history crosses the import's edge.
window.addEventListener('pageshow', (event) => {
  if (!event.persisted || !currentImport) return;
  stampEntry('');
  handledStep = currentStep();
  openFamily(routeFamily().id);
});
syncFamily();

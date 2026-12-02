import { useCallback, useEffect, useRef, useState } from 'preact/hooks';
import type { FamilyExport } from '../engine/export-types';
import type { Refusal, Snapshot, WorkerRequest, WorkerResponse } from '../engine/protocol';
import type { LandCrossing } from '../motion/land-motion';
import { AnswerHeadline } from './AnswerHeadline';
import { CourtCheckTable } from './CourtCheckTable';
import { DateSlider, type DateTick } from './DateSlider';
import { EditSheet } from './EditSheet';
import { FamilyCards } from './FamilyCards';
import { JudgePage } from './JudgePage';
import { LandBar } from './LandBar';
import { LateHeirReplay, lateHeirId } from './LateHeirReplay';
import { ModelTestTable } from './ModelTestTable';
import { PathView } from './PathView';
import { RefusalToast } from './RefusalToast';
import { SignatureList } from './SignatureList';
import { Worksheet } from './Worksheet';

type Notice = { id: number; refusal: Refusal; name?: string };

function peopleOnPaths(paths: Snapshot['paths'], owners: string[]) {
  const people = new Set(owners);
  for (const { owner, lines } of paths) {
    if (!owners.includes(owner)) continue;
    for (const { start, steps } of lines) {
      people.add(start);
      for (const { from, to } of steps) {
        people.add(from);
        people.add(to);
      }
    }
  }
  return people;
}

export function Land({ family, initial, send, onRead, onError }: {
  family: FamilyExport;
  initial: Snapshot;
  send: (request: WorkerRequest) => Promise<WorkerResponse>;
  onRead: (snapshot: Snapshot) => void;
  onError: () => void;
}) {
  const [snapshot, setSnapshot] = useState(initial);
  const [year, setYear] = useState(Number(initial.asof.slice(0, 4)));
  const [failed, setFailed] = useState(false);
  const [selected, setSelected] = useState<string>();
  const [facts, setFacts] = useState(family.facts);
  const [deaths, setDeaths] = useState(family.deaths);
  const [editOpen, setEditOpen] = useState(false);
  const [edited, setEdited] = useState(false);
  const [busy, setBusy] = useState(false);
  const [editFailed, setEditFailed] = useState(false);
  const [undo, setUndo] = useState<{ asof: string; edited: boolean }>();
  const [comparison, setComparison] = useState<{ before: Snapshot; newHeir?: string }>();
  const [crossing, setCrossing] = useState<LandCrossing>();
  const [joining, setJoining] = useState<string[]>([]);
  const finishCrossing = useCallback((finished: LandCrossing) => {
    setCrossing((active) => active === finished ? undefined : active);
  }, []);
  const [notices, setNotices] = useState<Notice[]>([]);
  const [refusedLog, setRefusedLog] = useState<Notice[]>([]);
  const [route, setRoute] = useState(() => location.hash);
  const [signaturesOpen, setSignaturesOpen] = useState(false);
  const [todayRead, setTodayRead] = useState<{ facts: FamilyExport['facts']; snapshot?: Snapshot }>();
  const opener = useRef<HTMLButtonElement>(null);
  const editOpener = useRef<HTMLButtonElement>(null);
  const editing = useRef(false);
  const nextNotice = useRef(0);
  const wanted = useRef(initial.asof);
  const reading = useRef(false);
  const people = new Map(facts.people.map((person) => [person.id, person]));
  const names = new Map(facts.people.map(({ id, name }) => [id, name]));
  const [routePath, query] = route.slice(1).split('?');
  const params = new URLSearchParams(query);
  const worksheetToday = routePath === '/worksheet' && params.get('date') === 'today';
  const needsToday = worksheetToday || signaturesOpen;
  const today = new Date().toLocaleDateString('sv-SE');
  const todayResult = todayRead?.facts === facts ? todayRead : undefined;
  const settled = new Set(deaths.filter((death) => death.settled).map(({ person }) => person));
  const dates = facts.people.filter(({ id, died_to }) => died_to && settled.has(id))
    .sort((a, b) => a.died_to!.localeCompare(b.died_to!));
  const ticksByYear = new Map<number, DateTick>();
  for (const { name, died_to } of dates) {
    const asof = died_to!;
    const year = Number(asof.slice(0, 4));
    const previous = ticksByYear.get(year);
    ticksByYear.set(year, { year, asof, deaths: [...(previous?.deaths ?? []), name] });
  }
  const ticks = [...ticksByYear.values()];
  const highlighted = peopleOnPaths(snapshot.paths, selected ? [selected] : []);
  const replayHighlighted = peopleOnPaths(snapshot.paths, joining);

  function closePath() {
    setSelected(undefined);
    if (routePath.startsWith('/owner/')) location.hash = '/';
    requestAnimationFrame(() => opener.current?.focus());
  }

  function selectOwner(owner: string, button: HTMLButtonElement) {
    setCrossing(undefined);
    if (owner === selected) return closePath();
    opener.current = button;
    setSelected(owner);
  }

  function dismissNotice(id: number) {
    setNotices((list) => list.filter((notice) => notice.id !== id));
  }

  const newestNotice = notices[0]?.id;
  useEffect(() => {
    if (editOpen || newestNotice === undefined) return;
    function dismissOnEscape(event: KeyboardEvent) {
      if (event.key === 'Escape') dismissNotice(newestNotice!);
    }
    document.addEventListener('keydown', dismissOnEscape);
    return () => document.removeEventListener('keydown', dismissOnEscape);
  }, [editOpen, newestNotice]);

  function closeEdit() {
    setEditOpen(false);
    requestAnimationFrame(() => editOpener.current?.focus({ preventScroll: true }));
  }

  async function change(request: Extract<WorkerRequest, { kind: 'edit' | 'undo' }>) {
    if (reading.current || editing.current) return;
    setCrossing(undefined);
    editing.current = true;
    setBusy(true);
    setEditFailed(false);
    try {
      const child = request.kind === 'edit' ? request.changes.find((item) => item.kind === 'add_child') : undefined;
      const earlierDate = ticks.at(-1)?.asof ?? snapshot.asof;
      const before = child && earlierDate !== snapshot.asof
        ? await send({ kind: 'holdings', asof: earlierDate }) : snapshot;
      if (before.kind !== 'holdings') throw new Error('The previous shares did not load.');
      const reply = await send(request);
      if (reply.kind === 'refused') {
        const death = reply.detail.death;
        const notice = { id: ++nextNotice.current, refusal: reply, name: death ? names.get(death) ?? death : undefined };
        setNotices((list) => [notice, ...list].slice(0, 3));
        setRefusedLog((list) => [notice, ...list]);
        return;
      }
      if (reply.kind !== 'edited' && reply.kind !== 'undone') throw new Error('The edit did not replay.');
      setFacts(reply.facts);
      setDeaths(reply.deaths);
      setSnapshot(reply.snapshot);
      setYear(Number(reply.snapshot.asof.slice(0, 4)));
      setSelected(undefined);
      setFailed(false);
      setNotices([]);
      setComparison(child ? { before, newHeir: child.child } : undefined);
      setEdited(reply.kind === 'edited' || !!undo?.edited);
      setUndo(reply.kind === 'edited' ? { asof: snapshot.asof, edited } : undefined);
      if (editOpen || reply.kind === 'undone') closeEdit();
      onRead(reply.snapshot);
    } catch {
      setEditFailed(true);
      onError();
    } finally {
      editing.current = false;
      setBusy(false);
    }
  }

  async function choose(nextYear: number, linkedDate?: string) {
    if (editing.current) return;
    setCrossing(undefined);
    setYear(nextYear);
    const asof = linkedDate ?? ticksByYear.get(nextYear)?.asof ?? `${nextYear}-12-31`;
    wanted.current = asof;
    if (reading.current) return;
    reading.current = true;
    try {
      // If the slider changed during a query, only the newest result reaches the page.
      for (;;) {
        const date = wanted.current;
        const next = await send({ kind: 'holdings', asof: date });
        if (date !== wanted.current) continue;
        if (next.kind !== 'holdings' || next.asof !== date) throw new Error('The date did not update.');
        const crossed = dates.filter(({ died_to }) => died_to! > snapshot.asof && died_to! <= date);
        if (!linkedDate && crossed.length && !matchMedia('(prefers-reduced-motion: reduce)').matches) {
          setCrossing({ before: snapshot, after: next, deaths: crossed.map(({ id }) => id) });
        }
        setFailed(false);
        setSnapshot(next);
        if (date !== snapshot.asof) setComparison(undefined);
        onRead(next);
        break;
      }
    } catch {
      setYear(Number(snapshot.asof.slice(0, 4)));
      setFailed(true);
      onError();
    } finally {
      reading.current = false;
    }
  }

  useEffect(() => {
    function hashChanged() {
      setCrossing(undefined);
      setRoute(location.hash);
      window.scrollTo(0, 0);
    }
    window.addEventListener('hashchange', hashChanged);
    return () => window.removeEventListener('hashchange', hashChanged);
  }, []);

  useEffect(() => {
    const current = ['#/check', '#/judge'].includes(`#${routePath}`) ? `#${routePath}` : '#/';
    for (const link of document.querySelectorAll<HTMLAnchorElement>('.land-link')) {
      if (link.hash === current) link.setAttribute('aria-current', 'page');
      else link.removeAttribute('aria-current');
    }
    setSignaturesOpen(false);
    const owner = routePath.startsWith('/owner/') ? routePath.slice('/owner/'.length) : undefined;
    setSelected(owner && family.facts.people.some(({ id }) => id === owner) ? owner : undefined);
    const date = params.get('asof');
    const routeYear = Number(date?.slice(0, 4));
    if (date && /^\d{4}-\d{2}-\d{2}$/.test(date)
      && new Date(date).toJSON()?.slice(0, 10) === date
      && routeYear >= ticks[0].year - 1 && routeYear <= ticks.at(-1)!.year + 1) {
      void choose(routeYear, date);
    }
    if (routePath === '/check' || routePath === '/judge' || routePath === '/worksheet') {
      document.querySelector<HTMLElement>('main h1')?.focus({ preventScroll: true });
    }
  }, [route]);

  useEffect(() => {
    if (!needsToday || todayRead?.facts === facts) return;
    let stale = false;
    void send({ kind: 'holdings', asof: today }).then((result) => {
      if (!stale) setTodayRead({ facts, snapshot: result.kind === 'holdings' ? result : undefined });
    }, () => { if (!stale) setTodayRead({ facts }); });
    return () => { stale = true; };
  }, [needsToday, facts, today, send, todayRead]);

  if (routePath === '/judge') return <JudgePage />;
  if (routePath === '/check') return <article class="record-page">
    <h1 tabIndex={-1}>Court check</h1>
    <CourtCheckTable />
    <ModelTestTable />
  </article>;
  if (routePath === '/worksheet') return <Worksheet family={family} people={people}
    asof={worksheetToday ? today : snapshot.asof} edited={edited}
    snapshot={worksheetToday ? todayResult?.snapshot : snapshot} failed={!!todayResult && !todayResult.snapshot} />;

  const feedback = <>
    {editFailed && <p role="alert">The edit did not replay. Shares stayed the same.</p>}
    {notices.map(({ id, refusal, name }) => <RefusalToast key={id} refusal={refusal}
      name={name} dismiss={() => dismissNotice(id)} />)}
  </>;
  const hasLateHeir = names.has(lateHeirId);
  const headline = crossing?.before ?? snapshot;

  return <>
    <AnswerHeadline title={edited ? `${family.title} · Edited family` : family.title} asof={headline.asof} rows={headline.rows} />
    <div class="edit-actions">
      <button type="button" ref={editOpener} onClick={() => setEditOpen(true)}>Edit family</button>
      <button type="button" class="late-heir-action" aria-disabled={busy || hasLateHeir} onClick={() => {
        if (hasLateHeir) return;
        void change({ kind: 'edit', changes: [
          { kind: 'add_person', id: lateHeirId, name: 'Late heir (example)', born: ['1890-01-01', '1890-01-01'], alive_on: '1923-01-27' },
          { kind: 'add_child', child: lateHeirId, parent: 'rachel-norman-reed' },
        ] });
      }}>{busy && !editOpen ? 'Replaying' : hasLateHeir ? 'Late heir added' : 'Add a late heir'}</button>
      {undo && <button type="button" aria-disabled={busy}
        onClick={() => { void change({ kind: 'undo', asof: undo.asof }); }}>Undo edit</button>}
    </div>
    {editOpen ? <EditSheet people={facts.people} busy={busy} close={closeEdit}
      cancel={() => newestNotice === undefined ? closeEdit() : dismissNotice(newestNotice)}
      feedback={feedback} hasFeedback={editFailed || notices.length > 0}
      apply={(changes) => { void change({ kind: 'edit', changes }); }} /> : feedback}
    {snapshot.unclear.length > 0 && <p class="asof-note">Death date uncertain for {snapshot.unclear.map((id) => names.get(id) ?? id).join(', ')}.</p>}
    {failed && <p role="alert">The date did not update.</p>}
    {comparison && <LateHeirReplay before={comparison.before.rows} after={snapshot.rows} names={names}
      newHeir={comparison.newHeir} dismiss={() => setComparison(undefined)} />}
    <LandBar rows={snapshot.rows} asof={snapshot.asof} names={names} newHeir={comparison?.newHeir}
      selected={selected} select={selectOwner} crossing={crossing} childLinks={facts.child_of} lightLines={setJoining}
      finishCrossing={finishCrossing}
      signatures={<SignatureList snapshot={todayResult?.snapshot} people={people} load={setSignaturesOpen}
        failed={!!todayResult && !todayResult.snapshot} />}
      family={<FamilyCards facts={facts} asof={snapshot.asof} rows={snapshot.rows} newHeir={comparison?.newHeir}
        selected={selected} highlighted={highlighted} replayHighlighted={replayHighlighted} choose={selectOwner} />}
      path={selected && <PathView key={selected} owner={selected} names={names} rows={snapshot.rows}
        paths={snapshot.paths} close={closePath} />}>
      <DateSlider ticks={ticks} year={year} choose={(year) => { void choose(year); }} />
    </LandBar>
    {refusedLog.length > 0 && <details class="refused-log">
      <summary>Refused edits ({refusedLog.length})</summary>
      <ol>{refusedLog.map(({ id, name, refusal }) => <li key={id}>
        {name && <span>{name}: </span>}
        {refusal.detail.codes.join(', ')}
      </li>)}</ol>
    </details>}
  </>;
}

import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'preact/hooks';
import { createPortal } from 'preact/compat';
import type { FamilyExport } from '../engine/export-types';
import type { LeftOut } from '../engine/left-out';
import { parseShare, reducedShare } from '../engine/rational';
import type { Refusal, Snapshot, WorkerRequest, WorkerResponse } from '../engine/protocol';
import { reedFamilyId, type Holding } from '../engine/verify';
import type { LandCrossing } from '../motion/land-motion';
import { ActionBlock } from './ActionBlock';
import { dateText, stoppedHoldingText } from './answer';
import { AnswerHeadline } from './AnswerHeadline';
import { AsOfRefusal } from './AsOfRefusal';
import { CommandMenu } from './CommandMenu';
import { courtFamilies, courtFiguresAtDate, verdictWord } from './court-families';
import { courtChip } from './court-chip';
import { CourtCheckTable } from './CourtCheckTable';
import { LawSearch } from './LawSearch';
import { DateSlider, type DateTick } from './DateSlider';
import { EditSheet } from './EditSheet';
import { FamilyCards, type PassedStep } from './FamilyCards';
import { JudgePage } from './JudgePage';
import { LandBar } from './LandBar';
import { landContext } from './land-context';
import { LateHeirConfirm, type Eligibility } from './LateHeirConfirm';
import { LateHeirReplay, lateHeirId } from './LateHeirReplay';
import type { EditChange } from '../engine/edit-facts';
import { hasLateHeir as lateHeirIn, lateHeirChanges, lateHeirName, lateHeirParents } from '../engine/late-heir';
import { ModelTestTable } from './ModelTestTable';
import { OneHopCompare } from './OneHopCompare';
import { PathView } from './PathView';
import { RefusalCatalog } from './RefusalCatalog';
import { RefusalToast } from './RefusalToast';
import { SignatureList, WorksheetHref } from './SignatureList';
import { StoppedDeath } from './StoppedDeath';
import { StoreDownloads } from './StoreDownloads';
import { restoreFocusLater } from './focus';
import { UnderTheHood } from './UnderTheHood';
import { familyRoute, goTo, pageTitle, useRoute } from './router';
import { compareDate, WhatIf, WhatIfOutcome, type Asked, type Outcome } from './WhatIf';
import type { BothWays } from '../engine/protocol';
import { captionDeaths, replayCaption } from './replay-caption';
import { aliveWithoutDeath } from '../engine/what-if';
import { cardCanAnswer } from './card-what-if';
import { WillNotice } from './WillNotice';
import { Worksheet } from './Worksheet';
import { ownWords, recordedFixes, recordedMessages, toSettleRecord } from './to-settle-text';
import { landWaiting, singleTractInterest } from './land-waiting';

type Notice = { id: number; refusal: Refusal; name?: string };
type Facts = FamilyExport['facts'];
// How long a replay holds on its start, and on each death once its shares have moved.
const REPLAY_START_HOLD = 700;
const REPLAY_DEATH_HOLD = 1100;
type Deaths = FamilyExport['deaths'];
const phoneLayout = '(width < 900px)';

// A typed-in family also marks the death settle_all stopped at, so its year can be read: the share
// stays with that person, estate not worked out.
function deathTimeline(facts: Facts, deaths: Deaths, withStopped = false) {
  const settled = new Set(deaths.filter((death) => withStopped || death.settled).map(({ person }) => person));
  const dates = facts.people.filter(({ id, died_to }) => died_to && settled.has(id))
    .sort((a, b) => a.died_to!.localeCompare(b.died_to!));
  const ticksByYear = new Map<number, DateTick>();
  // Previous and Next death stop on each death's own last day, so two deaths in one year are two steps.
  const stepsByDate = new Map<string, DateTick>();
  for (const { name, died_to } of dates) {
    const asof = died_to!;
    const year = Number(asof.slice(0, 4));
    const previous = ticksByYear.get(year);
    ticksByYear.set(year, { year, asof, deaths: [...(previous?.deaths ?? []), name] });
    stepsByDate.set(asof, { year, asof, deaths: [...(stepsByDate.get(asof)?.deaths ?? []), name] });
  }
  return { dates, ticksByYear, ticks: [...ticksByYear.values()], steps: [...stepsByDate.values()] };
}

function asofForYear(year: number, ticks: ReadonlyMap<number, DateTick>) {
  return ticks.get(year)?.asof ?? `${year}-12-31`;
}

// The slider's first year is the year before the first death. Its date is the day before any
// recorded death could have happened, so it shows the first holding: December 31 of that year
// can fall inside a death range (J. J. Reed died between 1898 and 1899), or before anything the
// family file records (Frady's first death is April 28, 1971).
function replayStart(firstYear: number, facts: Facts) {
  const earliest = facts.people.map(({ died_from }) => died_from).filter((day): day is string => !!day).sort()[0];
  const yearEnd = `${firstYear}-12-31`;
  if (!earliest) return yearEnd;
  // An ISO date string parses as UTC with its four-digit year, so the day before is exact.
  const before = new Date(`${earliest}T00:00:00Z`);
  before.setUTCDate(before.getUTCDate() - 1);
  const dayBefore = before.toISOString().slice(0, 10);
  return dayBefore < yearEnd ? dayBefore : yearEnd;
}

// The owner's PASSED_TO steps on every line and tract, each once, at its earliest place on a line.
function passedSteps(paths: Snapshot['paths'], owner?: string) {
  const steps = new Map<string, PassedStep>();
  for (const { owner: holder, lines } of paths) {
    if (holder !== owner) continue;
    for (const line of lines) {
      line.steps.forEach(({ from, to }, order) => {
        const key = `${from}>${to}`;
        if ((steps.get(key)?.order ?? Infinity) > order) steps.set(key, { from, to, order });
      });
    }
  }
  return [...steps.values()];
}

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

export function Land({ family, initial, send, onRead, onError, hidden, startOwn, privateFamily, routeFamilyId, exportSha256 }: {
  family: Pick<FamilyExport, 'title' | 'facts' | 'deaths' | 'relate_version'>
    & Partial<Pick<FamilyExport, 'family_id' | 'quotes' | 'refusal_quotes' | 'to_settle'>>;
  initial: Snapshot;
  send: (request: WorkerRequest) => Promise<WorkerResponse>;
  onRead: (snapshot: Snapshot) => void;
  onError: () => void;
  hidden: boolean;
  startOwn?: () => void;
  privateFamily?: { sha256: string; openCourt?: () => void; changeFamily?: () => void };
  routeFamilyId?: string;
  // A court family's export digest, for the worksheet.
  exportSha256?: string;
}) {
  const [phone, setPhone] = useState(() => matchMedia(phoneLayout).matches);
  const [snapshot, setSnapshot] = useState(initial);
  const [failed, setFailed] = useState(false);
  const [selected, setSelected] = useState<string>();
  const [facts, setFacts] = useState(family.facts);
  const [deaths, setDeaths] = useState(family.deaths);
  const [editOpen, setEditOpen] = useState(false);
  // The late-heir question on screen: the Reed example in the top bar, or a card's person.
  const [askLateHeir, setAskLateHeir] = useState<{ parent: string; card: boolean }>();
  // screen: the date on screen when it was asked; asof: the date it compares, as the what-if form does.
  const [cardWhatIf, setCardWhatIf] = useState<{ person: string; screen: string; deaths: FamilyExport['deaths']; outcome?: Outcome }>();
  // Each card question asked; a reply to an older one, or to one closed, is dropped.
  const cardWhatIfTicket = useRef(0);
  const cardWhatIfOpener = useRef<HTMLButtonElement | null>(null);
  const [edited, setEdited] = useState(false);
  const [busy, setBusy] = useState(false);
  const [editFailed, setEditFailed] = useState(false);
  const [undo, setUndo] = useState<{ asof: string; edited: boolean }>();
  const [comparison, setComparison] = useState<{ before: Snapshot; newHeir?: string }>();
  // Compare what holdings.cypher finds at {0,1} with every hop for the snapshot on screen.
  const [oneHopOn, setOneHopOn] = useState(false);
  // Each read keeps the family it was read on and whether its date was the first holding.
  const [oneHopRead, setOneHopRead] = useState<{ snapshot: Snapshot; rows?: Holding[]; facts: Facts; start: boolean }>();
  const [crossing, setCrossing] = useState<LandCrossing>();
  const [joining, setJoining] = useState<string[]>([]);
  const finishCrossing = useCallback((finished: LandCrossing) => {
    setCrossing((active) => active === finished ? undefined : active);
  }, []);
  const [notices, setNotices] = useState<Notice[]>([]);
  const [refusedLog, setRefusedLog] = useState<Notice[]>([]);
  const [replayMode, setReplayMode] = useState<'starting' | 'playing'>();
  const { hash: route, path: routePath, params, view } = useRoute(!hidden);
  // The today worksheet's read, kept for the facts and the date it was read for.
  const [todayRead, setTodayRead] = useState<{ facts: FamilyExport['facts']; asof: string; snapshot?: Snapshot }>();
  // Bumped at local midnight while the today worksheet is open, so the page renders the new date.
  const [, setDayRolled] = useState(0);
  const opener = useRef<HTMLButtonElement>(null);
  const restorePathFocus = useRef(false);
  const editOpener = useRef<HTMLButtonElement>(null);
  const lateHeirOpener = useRef<HTMLButtonElement>(null);
  const editing = useRef(false);
  const nextNotice = useRef(0);
  const wanted = useRef(initial.asof);
  // Whether the wanted date is the replay's start, chosen by the slider or the replay. A date from
  // the address is always shown as that date, even on the same day.
  const wantedStart = useRef(false);
  const [startShown, setStartShown] = useState(false);
  const reading = useRef(false);
  const people = new Map(facts.people.map((person) => [person.id, person]));
  const names = new Map(facts.people.map(({ id, name }) => [id, name]));
  const worksheetToday = routePath === '/worksheet' && params.get('date') === 'today';
  const today = new Date().toLocaleDateString('sv-SE');
  const todayResult = todayRead?.facts === facts && todayRead.asof === today ? todayRead : undefined;
  const { dates, ticksByYear, ticks, steps } = useMemo(() => deathTimeline(facts, deaths, !!privateFamily), [facts, deaths, privateFamily]);
  const unclear = snapshot.unclear.length > 0;
  const rows = unclear ? [] : snapshot.rows;
  // A court family none of whose deaths could be worked out: the land shows the first holding, and
  // the headline says the shares are not worked out instead of counting the first holders.
  const stoppedFamily = !privateFamily && deaths.length > 0 && deaths.every(({ settled }) => !settled);
  const stoppedInterest = stoppedFamily && !unclear ? singleTractInterest(facts.tracts) : undefined;
  const stoppedLabel = stoppedFamily && !unclear
    ? stoppedInterest ? 'The split is not worked out.' : stoppedHoldingText(rows, names)
    : undefined;
  // The death a stopped family stops at, which its date line names.
  const firstStop = stoppedFamily
    ? deaths.find(({ settled, codes }) => !settled && codes.length > 0 && codes[0] !== 'earlier_death_refused') : undefined;
  const firstYear = ticks.length ? ticks[0].year - 1 : undefined;
  const startDate = useMemo(() => firstYear === undefined ? undefined : replayStart(firstYear, facts), [firstYear, facts]);
  // The replay's first step: the first holding, before any recorded death.
  const atStart = startShown && startDate !== undefined && snapshot.asof === startDate;
  const year = atStart ? firstYear! : Number(snapshot.asof.slice(0, 4));
  const lastTick = ticks.at(-1);
  const shownDate = firstYear === undefined ? undefined : snapshot.asof;
  const courtCase = privateFamily ? undefined : courtFamilies.find(({ familyId }) => familyId === family.family_id);
  const court = courtCase && !edited ? { url: courtCase.url,
    figures: courtFiguresAtDate(courtCase.figures, snapshot.asof, facts.people) } : undefined;
  // A court family's line for what would settle the rest, as its export records it. Like the stop card
  // it goes on, it states the record, not the date: the land's dates follow its worked-out deaths and
  // need not reach the refused one (Jones's stop at 1925; her daughter died in 1950). Never for an
  // edited family, whose deaths the export no longer describes.
  const toSettle = toSettleRecord(privateFamily || edited ? undefined : family.to_settle, facts);
  // The recorded refused death's own reasons and fixes, naming its people, wherever its codes still
  // match (a death an edit settles again carries its own, ownWords below); the line above doesn't
  // stay, since the edit can change the shares it counts.
  const recorded = privateFamily ? undefined : family.to_settle;
  // The dated bar and its waiting line use the same holdings. The undated stopped bar summarizes
  // the first stop in the record. The export's reasons only describe the unedited court family.
  const waiting = privateFamily || edited ? undefined : landWaiting(family.to_settle, facts, stoppedLabel ? undefined : rows);
  // The start names no date: the CLI calls Frady's start before its record, and the shares are
  // simply the first holding.
  const displayDate = atStart ? undefined : shownDate;
  // The one-hop switch belongs to a court family with recorded deaths. It stays in place on every step of
  // the timeline, so the bar does not move as the replay or the slider goes; a date the land refuses
  // has no shares to compare, so it shows no comparison.
  const canSwitch = !privateFamily && !stoppedFamily && firstYear !== undefined;
  const canCompare = canSwitch && !unclear && rows.length > 0;
  useEffect(() => {
    if (!canCompare || hidden || view !== '/') return;
    let live = true;
    const asked = { snapshot, facts, start: atStart };
    send({ kind: 'one_hop', asof: asked.snapshot.asof }).then((reply) => {
      if (!live) return;
      setOneHopRead({ ...asked, rows: reply.kind === 'one_hop' && reply.asof === asked.snapshot.asof ? reply.rows : undefined });
    }, () => { if (live) setOneHopRead(asked); });
    return () => { live = false; };
  }, [canCompare, hidden, view, snapshot, facts, atStart, send]);
  // The deaths on the slider's step: those in the year shown, on or before its date. The family
  // chart marks each relative who took nothing at them, in the CLI's words (cypher/left_out.cypher).
  const stepKey = atStart || unclear ? '' : dates.filter(({ died_to }) => died_to!.slice(0, 4) === snapshot.asof.slice(0, 4)
    && died_to! <= snapshot.asof).map(({ id }) => id).join(' ');
  // The narration under the bar: the latest death up to the date on screen (every death of that year),
  // from the record, so the replay reads death by death. Each year's line is laid in the same place,
  // so the box keeps the tallest line's height on every date and the slider and family never move.
  const passedOn = new Set(snapshot.paths.flatMap(({ lines }) => lines.flatMap(({ steps }) => steps.map(({ from }) => from))));
  const captionYears = privateFamily ? [] : [...new Set(dates.map(({ died_to }) => died_to!.slice(0, 4)))];
  const captionFor = (year: string, form: 'current' | 'shares' | 'none' | 'longest') =>
    replayCaption(captionDeaths({ dated: dates, deaths, names, passedOn, asof: snapshot.asof }, year, form));
  const captionYear = atStart || unclear ? undefined
    : dates.filter(({ died_to }) => died_to! <= snapshot.asof).at(-1)?.died_to!.slice(0, 4);
  const [leftOutRead, setLeftOutRead] = useState<{ facts: Facts; deaths: Deaths; key: string; persons: Record<string, LeftOut[]> }>();
  useEffect(() => {
    if (!stepKey) return;
    let live = true;
    const asked = { facts, deaths, key: stepKey };
    send({ kind: 'left_out', persons: stepKey.split(' '), privateFamily: !!privateFamily }).then((reply) => {
      if (live && reply.kind === 'left_out') setLeftOutRead({ ...asked, persons: reply.persons });
    }, () => undefined);
    return () => { live = false; };
  }, [stepKey, facts, deaths, privateFamily, send]);
  // What each death on the step wrote to the graph: its SETTLED_UNDER rule and each PASSED_TO
  // share. A court family's replay reads them back from the store (store_relationships.cypher); a
  // typed-in family's are the settlement its own graph just wrote (own-family.ts writeDeath).
  // The tab writes every death once, when it replays the family, so this is a record of that
  // write, not of the slider moving. The sum is the shares' own, so a write that did not add up
  // would show it.
  const written = (person: string) => {
    const death = deaths.find((entry) => entry.person === person && entry.settled && entry.era);
    if (!death) return undefined;
    // Two people can share a recorded name (Jones names two children "another child ... (not named)"),
    // so a repeated name carries its id and each write stays distinct.
    const name = (id: string) => {
      const label = names.get(id) ?? id;
      return facts.people.filter((entry) => entry.name === label).length > 1 ? `${label} [${id}]` : label;
    };
    const sum = death.shares.reduce((total, share) => {
      const { num, den } = parseShare(share);
      return reducedShare(total.num * den + num * total.den, total.den * den);
    }, { num: 0n, den: 1n });
    return { passed: death.shares.length, sum, lines: [`(${name(person)})-[:SETTLED_UNDER]->(${death.era})`,
      ...death.shares.map(({ heir, num, den }) => `(${name(person)})-[:PASSED_TO ${num}/${den}]->(${name(heir)})`)] };
  };
  // A court family's stopped death that stops for one reason may have one question with two answers
  // (the widow's election, or whether one relative outlived the person who died). The worker works
  // out each answer by the page's own edit on a copy (both-ways.ts) and says which deaths have none.
  const bothWaysAsked = privateFamily ? '' : deaths.filter(({ settled, codes }) => !settled && codes.length === 1
    && (codes[0] === 'election_unknown' || codes[0] === 'survivorship_unclear')).map(({ person }) => person).join(' ');
  const [bothWaysRead, setBothWaysRead] = useState<{ facts: Facts; deaths: Deaths; ways: Record<string, BothWays | null> }>();
  useEffect(() => {
    if (!bothWaysAsked || hidden) return;
    // Match Python's both_ways.py: use the last day among the deaths the record lists for replay.
    const listed = new Set(family.deaths.map(({ person }) => person));
    const asof = facts.people.flatMap(({ id, died_to }) => listed.has(id) && died_to ? [died_to] : []).sort().at(-1);
    if (!asof) return;
    let live = true;
    const asked = { facts, deaths };
    void Promise.all(bothWaysAsked.split(' ').map((person) => send({ kind: 'both_ways', person, asof }).then(
      (reply) => [person, reply.kind === 'both_ways' && reply.person === person ? reply.ways : null] as const,
      () => [person, null] as const))).then((entries) => {
      if (live) setBothWaysRead({ ...asked, ways: Object.fromEntries(entries) });
    });
    return () => { live = false; };
  }, [bothWaysAsked, hidden, facts, deaths, family.deaths, send]);
  // Answers read for another family state, or before an edit, are not shown.
  const bothWaysShown = bothWaysRead?.facts === facts && bothWaysRead.deaths === deaths ? bothWaysRead.ways : undefined;
  // A left-out read for another step, or from before an edit, is not shown.
  const leftOutFresh = leftOutRead?.facts === facts && leftOutRead.deaths === deaths && leftOutRead.key === stepKey;
  const stepDeaths = stepKey ? stepKey.split(' ').map((person) => ({ person, name: names.get(person) ?? person,
    written: written(person),
    rows: leftOutFresh ? leftOutRead.persons[person] ?? [] : [] }))
    .filter(({ written: writes, rows: left }) => writes !== undefined || left.length > 0) : [];
  // A card is marked only on a step with one death, so the mark names no other death, and never
  // next to a share: a widow who took dower took something, and so does an owner.
  const tookNothingMarks = new Map(stepKey && !stepKey.includes(' ') ? stepDeaths.flatMap(({ rows: left }) => left
    .filter(({ reason, person }) => reason !== 'took_dower' && !rows.some(({ owner }) => owner === person))
    .map(({ person, reason }) => [person, reason] as const)) : []);
  // Each share still held by an estate the record stopped at, by owner, with the person whose death it
  // waits on, as to_settle counts them: an estate whose own death was refused waits on that death, and
  // one the replay never reached (earlier_death_refused) waits on the refused death before it. An
  // estate the record lists no reason for (a death never listed) is not marked.
  const refusedFirst = deaths.find(({ settled, codes }) => !settled && codes.length > 0 && codes[0] !== 'earlier_death_refused');
  const waitingOn = new Map(rows.flatMap(({ owner, died_unsettled }) => {
    const own = died_unsettled ? deaths.find(({ person }) => person === owner) : undefined;
    if (!own || own.settled || !own.codes.length) return [];
    const on = own.codes[0] !== 'earlier_death_refused' ? owner : refusedFirst?.person;
    return on ? [[owner, names.get(on) ?? on] as const] : [];
  }));
  // The open comparison can keep its last dated read while a new one loads. An edit drops that read.
  const oneHopShown = oneHopRead?.facts === facts ? oneHopRead : undefined;
  const oneHopPending = oneHopShown !== undefined && oneHopShown.snapshot !== snapshot;
  const landHref = familyRoute('/', routeFamilyId);
  const worksheetHref = familyRoute('/worksheet', routeFamilyId);
  const reedExamples = !privateFamily && !routeFamilyId;
  // A court family's dead person can take one late heir at a time; a private family adds children in its form.
  const heirParents = privateFamily || unclear ? new Set<string>() : lateHeirParents(facts, deaths, snapshot.asof);
  // A question closes when the land is left, and a card's question when its card stops offering a
  // late heir: another date, another edit.
  const askedGone = !!askLateHeir && (hidden || view !== '/'
    || askLateHeir.card && !heirParents.has(askLateHeir.parent));
  useEffect(() => {
    if (!askedGone) return;
    setAskLateHeir(undefined);
    restoreFocusLater(() => editOpener.current, () => document.querySelector('dialog.late-heir-confirm'));
  }, [askedGone]);
  // The one-tap what-if on a death card: the same question as the what-if form's "No recorded death",
  // on the same date (the end of every recorded death, so every later death is worked out too), on a
  // copy. Only settled deaths that are over by the date on screen qualify.
  const settledDeaths = new Set(deaths.filter(({ settled }) => settled).map(({ person }) => person));
  // A card whose what-if could only stop has no What if? (card-what-if.ts).
  const whatIfPeople = unclear || atStart ? new Set<string>()
    : new Set(facts.people.filter((person) => settledDeaths.has(person.id) && !!person.died_to
      && person.died_to <= snapshot.asof && cardCanAnswer(person, facts.people, settledDeaths)).map(({ id }) => id));
  // An answer belongs to the family, the edits and the date on screen when it was asked, on the land.
  const cardWhatIfShown = cardWhatIf && !hidden && view === '/' && cardWhatIf.deaths === deaths
    && cardWhatIf.screen === snapshot.asof && whatIfPeople.has(cardWhatIf.person) ? cardWhatIf : undefined;
  // Once it stops showing (another date, an edit, another page), it is gone, and a late reply with it.
  const cardWhatIfGone = !!cardWhatIf && !cardWhatIfShown;
  useEffect(() => {
    if (!cardWhatIfGone) return;
    cardWhatIfTicket.current++;
    setCardWhatIf(undefined);
  }, [cardWhatIfGone]);
  // An answer opens above the cards. Nothing on screen may move under a pointer when it arrives: the
  // page scrolls to its heading only while the date controls are off screen (the heading sits just
  // under them otherwise), and focus moves to it only if it is still on the button that asked.
  const cardWhatIfAnswer = cardWhatIfShown?.outcome;
  useEffect(() => {
    if (!cardWhatIfAnswer) return;
    const heading = document.querySelector<HTMLElement>('.what-if-card :is(h2, [role="alert"])');
    const controls = document.querySelector('.date-slider')?.getBoundingClientRect();
    const controlsOnScreen = !!controls && controls.bottom > 0 && controls.top < window.innerHeight;
    // The heading, not the whole card: a card taller than the screen would otherwise show its end.
    if (!controlsOnScreen) heading?.scrollIntoView({ block: 'nearest' });
    const active = document.activeElement;
    if (!active || active === document.body || active === cardWhatIfOpener.current) heading?.focus({ preventScroll: true });
  }, [cardWhatIfAnswer]);

  async function askCardWhatIf(person: string, button: HTMLButtonElement) {
    if (cardWhatIfShown?.person === person) return closeCardWhatIf();
    // While another date loads, the cards on screen belong to the old date: they wait.
    if (reading.current) return;
    const who = people.get(person);
    if (!who) return;
    setReplayMode(undefined);
    cardWhatIfOpener.current = button;
    const screen = snapshot.asof;
    const asof = compareDate(facts, null);
    const asked: Asked = { person, died: null, asof, deaths };
    const ticket = ++cardWhatIfTicket.current;
    setCardWhatIf({ person, screen, deaths });
    const alive = aliveWithoutDeath(who);
    let outcome: Outcome;
    try {
      const reply = await send({ kind: 'what_if', person, died: null, asof, privateFamily: !!privateFamily,
        ...(alive ? { alive_on: alive } : {}) });
      outcome = reply.kind === 'what_if' && reply.person === person && reply.after.asof === asof
        ? { asked, before: reply.before, after: reply.after, stopped: reply.stopped, graph: reply.graph }
        : reply.kind === 'refused' ? { asked, refusal: reply } : { asked, failed: true };
    } catch {
      outcome = { asked, failed: true };
    }
    if (ticket === cardWhatIfTicket.current) setCardWhatIf({ person, screen, deaths, outcome });
  }

  function closeCardWhatIf() {
    cardWhatIfTicket.current++;
    setCardWhatIf(undefined);
    restoreFocusLater(() => cardWhatIfOpener.current, () => document.querySelector('.what-if-card'));
  }
  const highlighted = peopleOnPaths(snapshot.paths, selected ? [selected] : []);
  const replayHighlighted = peopleOnPaths(snapshot.paths, joining);

  function closePath() {
    restorePathFocus.current = true;
    setSelected(undefined);
    if (routePath.startsWith('/owner/')) goTo(landHref);
  }

  useLayoutEffect(() => {
    if (selected || !restorePathFocus.current) return;
    restorePathFocus.current = false;
    // A path opened from a link (#/owner/...) has no opener on the page: focus the land's answer
    // heading, never leave it on the body.
    const target = opener.current?.isConnected ? opener.current : document.querySelector<HTMLElement>('#land h1');
    target?.focus();
  }, [selected]);

  function selectOwner(owner: string, button: HTMLButtonElement) {
    setReplayMode(undefined);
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
    if (hidden || editOpen || newestNotice === undefined) return;
    function dismissOnEscape(event: KeyboardEvent) {
      if (event.key === 'Escape' && !document.querySelector('dialog:modal')) dismissNotice(newestNotice!);
    }
    document.addEventListener('keydown', dismissOnEscape);
    return () => document.removeEventListener('keydown', dismissOnEscape);
  }, [hidden, editOpen, newestNotice]);

  // Escape closes an owner's path as it closes a notice, and a notice on screen goes first. Focus
  // goes back to the owner that opened it. On a phone the path is a modal dialog, which closes
  // itself on Escape (PathView's cancel). A layout effect, so an Escape the moment the path opens
  // isn't lost while the listener waits for the next frame.
  const pathOpen = !!selected && !unclear && view === '/';
  useLayoutEffect(() => {
    if (hidden || editOpen || !pathOpen || newestNotice !== undefined) return;
    function closeOnEscape(event: KeyboardEvent) {
      if (event.key === 'Escape' && !event.defaultPrevented && !document.querySelector('dialog:modal')) closePath();
    }
    document.addEventListener('keydown', closeOnEscape);
    return () => document.removeEventListener('keydown', closeOnEscape);
  }, [hidden, editOpen, pathOpen, newestNotice, routePath, landHref]);

  // The tab names the page on screen, and a court family's land by the family.
  useEffect(() => {
    if (!hidden) document.title = pageTitle(view, family.title);
  }, [hidden, view, route, family.title]);

  function closeEdit() {
    setEditOpen(false);
    restoreFocusLater(() => editOpener.current, () => document.querySelector('dialog[aria-label="Edit family"]'));
  }

  async function change(request: Extract<WorkerRequest, { kind: 'edit' | 'undo' }>) {
    if (reading.current || editing.current) return;
    setReplayMode(undefined);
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

  // A stop card's election, recorded through the same edit as Edit family; the edit then settles the
  // stopped deaths again, so the land shows what the election settled. While the card is there focus
  // stays on its control. Once the death is worked out its card is gone, so focus moves to the land's
  // answer, which now names the owners.
  async function recordElection(person: string, election: 'child_part' | 'dower') {
    // change() skips while a date read or another edit runs, and the button can't see that read, so
    // wait for it (at most about 5 s) rather than drop the choice silently.
    for (let tries = 0; tries < 100 && (reading.current || editing.current); tries++) {
      await new Promise((resolve) => window.setTimeout(resolve, 50));
    }
    await change({ kind: 'edit', changes: [{ kind: 'record_election', id: person, election }] });
    // Scrolled into view, unlike restoreFocusLater: the person was down at the card, and the heading
    // that now names the owners may be off screen.
    requestAnimationFrame(() => {
      const active = document.activeElement;
      if (active && active !== document.body) return;
      document.querySelector<HTMLElement>('h1[tabindex="-1"]')?.focus();
    });
  }

  // linkedDate is a date read from the address; stepDate is a death's own day, from Previous or Next death.
  async function choose(year: number | ((activeYear: number) => number), linkedDate?: string, stepDate?: string) {
    if (editing.current) return;
    setCrossing(undefined);
    const activeDate = reading.current ? wanted.current : snapshot.asof;
    // The year the slider shows: the start reads as the first year, though its date is earlier.
    const activeStart = reading.current ? wantedStart.current : atStart;
    const activeYear = activeStart && firstYear !== undefined ? firstYear : Number(activeDate.slice(0, 4));
    const nextYear = typeof year === 'number' ? year : year(activeYear);
    const start = !linkedDate && !stepDate && nextYear === firstYear && startDate !== undefined;
    const asof = linkedDate ?? stepDate ?? (start && startDate ? startDate : asofForYear(nextYear, ticksByYear));
    if (asof !== activeDate) {
      setNotices([]);
      // A card's what-if belongs to the date it was asked on: a reply still on its way is dropped, so
      // it can't open and take focus while the new date loads.
      cardWhatIfTicket.current++;
      setCardWhatIf(undefined);
    }
    wanted.current = asof;
    wantedStart.current = start;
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
        if (!linkedDate && !unclear && !next.unclear.length && crossed.length
          && !matchMedia('(prefers-reduced-motion: reduce)').matches) {
          setCrossing({ before: snapshot, after: next, deaths: crossed.map(({ id }) => id) });
        }
        if (next.unclear.length) setSelected(undefined);
        setFailed(false);
        setSnapshot(next);
        setStartShown(wantedStart.current);
        if (date !== snapshot.asof) setComparison(undefined);
        onRead(next);
        break;
      }
    } catch {
      setFailed(true);
      onError();
    } finally {
      reading.current = false;
    }
  }

  useEffect(() => {
    if (!replayMode) return;
    if (hidden || view !== '/' || failed || !lastTick || matchMedia('(prefers-reduced-motion: reduce)').matches) {
      setReplayMode(undefined);
      return;
    }
    if (replayMode === 'starting') {
      if (year === firstYear) setReplayMode('playing');
      return;
    }
    if (crossing) return;
    // Step from one death to the next, holding on each, not through the years between, where nothing
    // changes (Reed spent most of its replay on 1900 to 1919). The steps are Previous and Next
    // death's, one per death day, so two deaths in one year are two stops.
    const next = steps.find((step) => step.asof > snapshot.asof);
    if (!next) {
      setReplayMode(undefined);
      return;
    }
    const timer = window.setTimeout(() => {
      // Reduced motion turned on during the hold stops the replay here, not one step later.
      if (matchMedia('(prefers-reduced-motion: reduce)').matches) {
        setReplayMode(undefined);
        return;
      }
      void choose(next.year, undefined, next.asof);
    }, year === firstYear ? REPLAY_START_HOLD : REPLAY_DEATH_HOLD);
    return () => window.clearTimeout(timer);
  }, [hidden, replayMode, view, failed, crossing, year, firstYear, lastTick, steps, snapshot.asof]);

  useEffect(() => {
    setCrossing(undefined);
    if (hidden) return;
    if (privateFamily) { setSelected(undefined); return; }
    const owner = routePath.startsWith('/owner/') ? routePath.slice('/owner/'.length) : undefined;
    // The family on screen, with any edit, so a link to a person Edit family added opens their paths.
    const routeOwner = owner && facts.people.some(({ id }) => id === owner) ? owner : undefined;
    // A path the address opens has no row or card that opened it, so closing it focuses the land's
    // heading, not a row clicked for an earlier path.
    if (routeOwner) opener.current = null;
    setSelected(routeOwner);
    const date = params.get('asof');
    const routeYear = Number(date?.slice(0, 4));
    // The slider's first stop is the day before the earliest death. When that falls in the year
    // before firstYear (Reed's 1897-12-31), a link carrying it opens the start; in range, it is
    // read as the dated link it is.
    if (firstYear !== undefined && date !== null && date === startDate && routeYear < firstYear) void choose(firstYear);
    else if (firstYear !== undefined && lastTick && date && /^\d{4}-\d{2}-\d{2}$/.test(date)
      && new Date(date).toJSON()?.slice(0, 10) === date
      && routeYear >= firstYear && routeYear <= lastTick.year + 1) {
      void choose(routeYear, date);
    }
  }, [route]);

  useEffect(() => {
    if (hidden || !worksheetToday || todayResult) return;
    let stale = false;
    void send({ kind: 'holdings', asof: today }).then((result) => {
      if (!stale) setTodayRead({ facts, asof: today, snapshot: result.kind === 'holdings' ? result : undefined });
    }, () => { if (!stale) setTodayRead({ facts, asof: today }); });
    return () => { stale = true; };
  }, [hidden, worksheetToday, facts, today, send, todayResult]);

  // A tab left open on the today worksheet moves to the new date a second after local midnight,
  // and the read above runs again for it. The date is checked when this runs (a render just before
  // midnight can run its effects just after) and again at the next midnight, at most 15 minutes
  // apart, so a timer that fires early or late after a time zone change still moves the page.
  useEffect(() => {
    if (hidden || !worksheetToday) return;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const check = () => {
      const now = new Date();
      if (now.toLocaleDateString('sv-SE') !== today) {
        setDayRolled((rolls) => rolls + 1);
        return;
      }
      const midnight = new Date(now.getFullYear(), now.getMonth(), now.getDate() + 1).getTime();
      timer = setTimeout(check, Math.min(midnight - now.getTime() + 1000, 15 * 60_000));
    };
    check();
    return () => clearTimeout(timer);
  }, [hidden, worksheetToday, today]);

  useLayoutEffect(() => {
    const media = matchMedia(phoneLayout);
    const resize = () => setPhone(media.matches);
    media.addEventListener('change', resize);
    resize();
    return () => media.removeEventListener('change', resize);
  }, []);

  if (hidden) return null;

  const showFamily = () => {
    goTo(landHref);
    setSelected(undefined);
    setReplayMode(undefined);
    if (lastTick) void choose(lastTick.year, lastTick.asof);
  };
  // The menu and case picker share the same court-family choices. A typed-in family lists only itself in the menu.
  const menuFamilies = privateFamily ? [{ label: family.title, arrow: true, run: showFamily }]
    : courtFamilies.map(({ title, familyId, verdict, href }) => familyId === family.family_id
      ? { label: title, arrow: true, detail: verdictWord(verdict), current: true, run: showFamily }
      : { label: title, arrow: true, detail: verdictWord(verdict), run: () => goTo(href) });
  const menu = createPortal(<CommandMenu families={menuFamilies} actions={[
      { label: 'Land', arrow: true, run: () => goTo(landHref) },
      ...(!privateFamily ? [{ label: 'Edit family', arrow: true, run: () => {
        goTo(landHref);
        setReplayMode(undefined);
        setSelected(undefined);
        setEditOpen(true);
      } }] : []),
      { label: 'Court check', arrow: true, run: () => goTo('#/check') },
      { label: 'Print worksheet', arrow: true, run: () => goTo(worksheetHref) },
      { label: 'For judges', arrow: true, run: () => goTo('#/judge') },
      { label: 'Under the hood', arrow: true, run: () => goTo('#/judge?section=under-the-hood') },
    ]} />, document.querySelector('#command-menu')!);

  const hood = { facts, snapshot, send, privateFamily: !!privateFamily };
  // Ask the graph reads the court family's graph, so it is offered only while one is on screen.
  if (routePath === '/judge') return <>{menu}<JudgePage revealHood={params.get('section') === 'under-the-hood'}
    revealAsk={params.get('section') === 'ask'} live={hood}
    ask={privateFamily ? undefined : { send, family: family.family_id ?? family.title,
      // As the land's headline names it: an edited family's graph isn't the record's.
      title: edited ? `${family.title} · Edited family` : family.title, asof: snapshot.asof, facts, deaths,
      // The land refuses this date, so Ask doesn't run a question that skips the date-range check.
      unclear: snapshot.unclear.length > 0,
      // The years a link can open the land on: the slider's range. A family with no recorded death has none.
      years: firstYear !== undefined && lastTick ? { first: firstYear, last: lastTick.year + 1, start: startDate } : null }} /></>;
  if (routePath === '/check') return <>{menu}<article class="record-page">
    <h1 tabIndex={-1}>Court check</h1>
    <CourtCheckTable caseId={params.get('case')} />
    <LawSearch send={send} />
    <ModelTestTable />
    <RefusalCatalog />
    <StoreDownloads />
  </article></>;
  if (routePath === '/worksheet') return <>{menu}<Worksheet family={family} people={people} deaths={deaths} married={facts.married} childLinks={facts.child_of}
    ownStore={privateFamily?.sha256} exportSha256={exportSha256}
    asof={worksheetToday ? today : displayDate} edited={edited}
    snapshot={worksheetToday ? todayResult?.snapshot : snapshot} failed={!!todayResult && !todayResult.snapshot} /></>;

  // People on any loop a refused edit on screen would close, framed on the family cards.
  const looped = new Set(notices.flatMap(({ refusal }) => refusal.detail.loop?.ids ?? []));
  const feedback = <>
    {editFailed && <p role="alert">The edit did not replay. Shares stayed the same.</p>}
    {notices.map(({ id, refusal, name }) => <RefusalToast key={id} refusal={refusal}
      name={name} names={names} dismiss={() => dismissNotice(id)} />)}
  </>;
  const hasLateHeir = lateHeirIn(facts);
  function answerLateHeir(eligible: Eligibility) {
    const asked = askLateHeir;
    // While a date is still loading the question stays open and sends nothing: the press counts
    // once the date has landed, against the cards that date offers. Nothing waits in the background.
    if (!asked || reading.current) return;
    setAskLateHeir(undefined);
    // A card that no longer offers a late heir sends nothing.
    if (asked.card && !heirParents.has(asked.parent)) return;
    const changes = asked.card ? lateHeirChanges(facts, asked.parent, eligible) : [
      { kind: 'add_person', id: lateHeirId, name: lateHeirName, born: ['1890-01-01', '1890-01-01'], alive_on: '1923-01-27' },
      { kind: 'add_child', child: lateHeirId, parent: 'rachel-norman-reed', eligible },
    ] satisfies EditChange[];
    if (changes) void change({ kind: 'edit', changes });
  }
  const secondaryActions = <>
    {privateFamily ? <>
      <ActionBlock arrow onClick={() => { setSelected(undefined); goTo(worksheetHref); }}>Open worksheet</ActionBlock>
      {privateFamily.changeFamily && <ActionBlock arrow onClick={privateFamily.changeFamily}>Change this family</ActionBlock>}
      {privateFamily.openCourt && <ActionBlock arrow onClick={privateFamily.openCourt}>Back to court family</ActionBlock>}
    </> : <ActionBlock ref={editOpener} onClick={() => { setReplayMode(undefined); setEditOpen(true); }}>Edit family</ActionBlock>}
    {startOwn && <ActionBlock arrow onClick={startOwn}>{privateFamily ? 'Start another family' : 'Start your own family'}</ActionBlock>}
    {reedExamples &&
      <ActionBlock ref={lateHeirOpener} aria-disabled={busy || hasLateHeir} onClick={() => {
        if (hasLateHeir || busy) return;
        setAskLateHeir({ parent: 'rachel-norman-reed', card: false });
      }}>{busy && !editOpen ? 'Replaying' : hasLateHeir ? 'Late heir added' : 'Add a late heir'}</ActionBlock>}
    {undo && <button type="button" aria-disabled={busy}
      onClick={() => { void change({ kind: 'undo', asof: undo.asof }); }}>Undo edit</button>}
  </>;

  return <>
    {menu}
    <AnswerHeadline title={edited ? `${family.title} · Edited family` : family.title} asof={shownDate} beforeDeaths={atStart}
      stoppedAt={firstStop ? `Stopped at the death of ${names.get(firstStop.person) ?? firstStop.person}` : undefined}
      families={privateFamily ? undefined : menuFamilies}
      context={privateFamily ? undefined : landContext(facts)}
      rows={rows} unclear={unclear} stopped={stoppedFamily} editStopped={notices.length > 0 && !replayMode}
      // The sealed court check's counts, one tap from the first screen. A private family has none.
      chip={privateFamily ? undefined : <a class="court-chip" href="#/check">{courtChip}</a>} />
    {privateFamily && <WillNotice />}
    {/* A replay leaves out the death of someone who holds nothing, with no reason to show: no card. */}
    {deaths.filter(({ settled, codes }) => !settled && codes.length > 0).map((death) => {
      const { person, codes } = death;
      // An own family's stopped death says who each reason is about.
      const about = 'about' in death && Array.isArray(death.about) ? death.about as (string | null)[] : [];
      // And the statute that decides each reason, where one does: its sentence from code_quotes, its
      // cite and source from the quote row (refusal_quotes, or a quote a share already cites).
      const laws = (death.code_quotes ?? []).map((law) => {
        if (!law) return null;
        const row = [...family.refusal_quotes ?? [], ...family.quotes ?? []]
          .find(({ era, id }) => era === law.era && id === law.quote_id);
        return { sentence: law.sentence, ...(row ? { cite: row.cite, url: row.url } : {}) };
      });
      // A court family's death worked out on this graph carries the engine's own words for its codes: an
      // edit settles a stopped death again, and one that still refuses may stop on other reasons than
      // the record's. The record's to_settle words are the same wherever the codes still match.
      const own = privateFamily ? undefined : ownWords(death);
      return <StoppedDeath key={person} person={person} name={names.get(person) ?? person} codes={codes}
        about={about} laws={laws} typedIn={!!privateFamily} toSettle={person === family.to_settle?.death ? toSettle : undefined}
        messages={own?.messages ?? recordedMessages(recorded, person, codes)}
        fixes={own?.fixes ?? recordedFixes(recorded, person, codes)}
        // A typed-in family enters an election in its own form; a court family's card offers it here.
        recordElection={privateFamily ? undefined : { busy, record: (election) => { void recordElection(person, election); } }}
        bothWays={bothWaysShown?.[person] ?? undefined} names={names} />;
    })}
    {privateFamily && <p class="own-tract">{facts.tracts[0].name}</p>}
    {(!phone || firstYear !== undefined) && <div class="edit-actions">
      {firstYear !== undefined && <ActionBlock class="replay-action" onClick={() => {
        if (editing.current) return;
        if (replayMode) {
          setReplayMode(undefined);
          return;
        }
        setNotices([]);
        if (!matchMedia('(prefers-reduced-motion: reduce)').matches) setReplayMode('starting');
        void choose(firstYear);
      }}>{replayMode ? 'Pause replay' : `Replay from ${firstYear}`}</ActionBlock>}
      {!phone && secondaryActions}
    </div>}
    {editOpen ? <EditSheet people={facts.people} busy={busy} close={closeEdit} reedExamples={reedExamples}
      cancel={() => newestNotice === undefined ? closeEdit() : dismissNotice(newestNotice)}
      feedback={feedback} hasFeedback={editFailed || notices.length > 0}
      apply={(changes) => { void change({ kind: 'edit', changes }); }} /> : feedback}
    {askLateHeir && <LateHeirConfirm child={lateHeirName}
      parent={names.get(askLateHeir.parent) ?? askLateHeir.parent}
      answer={answerLateHeir} cancel={() => {
        const { parent, card } = askLateHeir;
        setAskLateHeir(undefined);
        // The card may have been drawn again while the question was open: find its + by person.
        restoreFocusLater(() => card
          ? document.querySelector<HTMLButtonElement>(`[data-add-heir="${CSS.escape(parent)}"]`) ?? editOpener.current
          : lateHeirOpener.current, () => document.querySelector('dialog.late-heir-confirm'));
      }} />}
    {failed && <p role="alert">The date did not update.</p>}
    {canSwitch && <OneHopCompare on={oneHopOn} toggle={() => setOneHopOn(!oneHopOn)}
      rows={canCompare ? oneHopShown?.rows : undefined} every={oneHopShown?.snapshot.rows} busy={oneHopPending}
      date={oneHopShown && !oneHopShown.start ? dateText(oneHopShown.snapshot.asof) : undefined}
      owners={oneHopShown?.snapshot.rows.length ?? 0} names={names}
      failed={canCompare && !!oneHopShown && !oneHopPending && !oneHopShown.rows} />}
    {!unclear && comparison && !comparison.before.unclear.length && <LateHeirReplay before={comparison.before.rows} after={rows} names={names}
      newHeir={comparison.newHeir} dismiss={() => setComparison(undefined)} />}
    <WorksheetHref.Provider value={worksheetHref}><LandBar rows={snapshot.rows} asof={displayDate} names={names} newHeir={comparison?.newHeir}
      selected={selected} select={selectOwner} crossing={crossing} childLinks={facts.child_of} lightLines={setJoining}
      finishCrossing={finishCrossing} refusal={unclear ? <AsOfRefusal snapshot={snapshot} people={people} /> : undefined}
      stoppedLabel={stoppedLabel} court={court} waitingOn={waitingOn} stoppedInterest={stoppedInterest}
      stoppedWaiting={stoppedLabel && firstStop ? names.get(firstStop.person) ?? firstStop.person : undefined}
      under={cardWhatIfShown && <div class="what-if-card" data-what-if-card={cardWhatIfShown.person}>
        {cardWhatIfShown.outcome
          ? <WhatIfOutcome outcome={cardWhatIfShown.outcome} people={facts.people} names={names} dismiss={closeCardWhatIf}
            privateFamily={!!privateFamily} recorded={recorded} level={2} />
          : <p role="status">Working it out on a copy.</p>}
      </div>}
      signatures={stoppedLabel ? <a class="record-action" href={worksheetHref}>Print worksheet</a>
        : <SignatureList snapshot={snapshot} people={people} beforeDeaths={atStart} />}
      family={(patterns) => <FamilyCards facts={facts} asof={snapshot.asof} rows={stoppedLabel ? [] : rows} patterns={patterns} newHeir={comparison?.newHeir}
        selected={selected} highlighted={highlighted} replayHighlighted={replayHighlighted} looped={looped}
        passed={selected ? passedSteps(snapshot.paths, selected) : undefined} stepDeaths={stepDeaths}
        tookNothingMarks={tookNothingMarks}
        addHeir={heirParents.size ? { parents: heirParents, busy,
          add: (parent) => {
            if (editing.current) return;
            setReplayMode(undefined);
            setAskLateHeir({ parent, card: true });
          } } : undefined}
        whatIf={whatIfPeople.size ? { people: whatIfPeople, asked: cardWhatIfShown?.person,
          busy: busy || !!replayMode || reading.current || (!!cardWhatIfShown && !cardWhatIfShown.outcome), ask: askCardWhatIf } : undefined}
        choose={unclear ? undefined : selectOwner} />}
      path={!unclear && selected && <PathView key={selected} owner={selected} snapshot={snapshot}
        tracts={facts.tracts} names={names} person={people.get(selected)}
        childLinks={privateFamily ? facts.child_of : undefined}
        courtFamilyId={edited || privateFamily ? undefined : family.family_id}
        // The family is named even for Reed, so Back to this link after switching family reads Reed.
        askHref={privateFamily ? undefined
          : `#/judge?family=${encodeURIComponent(routeFamilyId ?? reedFamilyId)}&asof=${snapshot.asof}&section=ask`}
        close={closePath} />}>
      {waiting && <p class="land-waiting" data-settles-most>{waiting.land}</p>}
      {captionYears.length > 0 && <div class="replay-caption">
        {captionYear && <p data-replay-caption>{captionFor(captionYear, 'current')}</p>}
        {captionYears.flatMap((year) => (['shares', 'none', 'longest'] as const).map((form) =>
          // The sizing text is drawn by CSS from data-size, so it holds the box open but is never the
          // page's text: a date whose shares are not known shows no fraction anywhere.
          <p key={`${year}-${form}`} aria-hidden="true" data-size={captionFor(year, form)} />))}
      </div>}
      {shownDate && <DateSlider ticks={ticks} steps={steps} asof={atStart ? `${firstYear}-12-31` : shownDate} choose={(year, date) => {
        setReplayMode(undefined);
        void choose(year, undefined, date);
      }} />}
      {phone && <div class="edit-actions">{secondaryActions}</div>}
    </LandBar></WorksheetHref.Provider>
    {privateFamily && <p class="asof-note">No sale or gift by an heir is recorded, and deeds are not read.</p>}
    {/* Also for a court family whose every death was refused: a refusal another law answers can be tried. */}
    <WhatIf facts={facts} deaths={deaths} names={names} send={send} privateFamily={!!privateFamily} recorded={recorded} />
    {refusedLog.length > 0 && <details class="refused-log">
      <summary>Refused edits ({refusedLog.length})</summary>
      <ol>{refusedLog.map(({ id, name, refusal }) => <li key={id}>
        {name && <span>{name}: </span>}
        {refusal.detail.codes.join(', ')}
      </li>)}</ol>
    </details>}
    <UnderTheHood live={hood} />
  </>;
}

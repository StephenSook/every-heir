import { createPortal, memo } from 'preact/compat';
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'preact/hooks';
import { facts as roachFacts } from '../../../data/export/roach-v-roach.json';
import { childEligibility, eligibilityRefusal } from '../engine/child-eligibility';
import type { FamilyExport } from '../engine/export-types';
import type { ElectionEra, OwnStep } from '../engine/own-family';
import type { Refusal, WorkerRequest, WorkerResponse } from '../engine/protocol';
import type { State } from '../engine/state-names';
import type { StateFamily, StateWorksheet } from '../engine/state-worksheet';
import { ActionBlock } from './ActionBlock';
import { CommandMenu } from './CommandMenu';
import { dateText } from './answer';
import { courtExample, courtExampleYear, heirLife, type Heir } from './court-example';
import {
  deathDateMessage, deathSpan, familyFieldLimits, firstHolder as holderId, isDate, openedIds, openFamilyValues, parseFamilyFile,
  saveFamilyValues, serializeFamilyFile, shareMessage, shareParts, type ChildLink, type FamilyFileValues,
} from './family-file';
import {
  holderMarriages, marriageCalls, repeatedMarriage, sexConflict, type MarriageRow,
} from './marriages';
import { familyLimits, familyShapeProblem, familySizeRefusal, familyValuesProblem, fileSizeRefusal } from './family-limits';
import { ownFamilyStatus } from './own-family-status';
import { personChoices, type PersonChoice } from './person-choices';
import { PrivacyNotice, privateText } from './PrivacyNotice';
import { linkedDateFits } from './land-dates';
import { openingAsOf, rowOrderIds, runOwnSteps } from './own-family-steps';
import { refusalCopy } from './refusal-text';
import { RefusalToast } from './RefusalToast';
import { goTo, pageTitle, useRoute } from './router';
import { WillNotice } from './WillNotice';
import {
  birthSpan, CompleteChildren, EstateQuestions, estateFacts, estateStatesByPerson, firstLand, stateLandAfterDeathEdit,
  StateLandFields, stateLandAfterEstateFactsEdit, stateLandAfterEstateStateEdit, stateLandAfterMarriageEdit, withoutAnswers,
  type ExtraLand, type StateEvidence, type StateFields,
} from './state-family-fields';
import './own-family.css';

const formTitle = 'Start your own family';
const tractId = 'tract';
// A JSON module's inferred type is narrower than the export type (each person's evidence keys
// differ), so it widens through unknown; the export itself is checked against Python in tests.
const roachExample = courtExample(roachFacts as unknown as FamilyExport['facts']);
const duplicateMarriage = Symbol('duplicate marriage');
const importGedcomLabel = 'Import GEDCOM file';
const sampleGedcomLabel = 'Try a sample GEDCOM file';
type Marriage = MarriageRow;
type GedcomUi = typeof import('./gedcom-import');

// The GEDCOM reader, its review and the sample are their own chunk, run the first time someone
// imports, so the page doesn't parse them at startup. The service worker precaches that chunk with
// the shell, so an import works offline. The file itself never leaves the tab.
let gedcomUi: Promise<GedcomUi> | undefined;
function loadGedcomUi() {
  gedcomUi ??= import('./gedcom-import').catch((error: unknown) => {
    gedcomUi = undefined;
    throw error;
  });
  return gedcomUi;
}
type FormRefusal = Refusal & { call?: OwnStep['call'] };

// A picker's people, built once per list of names and shared by every picker that shows them, so a
// keystroke that changes no name skips every picker's options.
const PersonOptions = memo(({ choices }: { choices: PersonChoice[] }) => <>
  {choices.map(({ value, label }) => <option value={value} key={value}>{label}</option>)}
</>);

function readFamilyText(file: File) {
  return new Promise<string | null>((resolve) => {
    const reader = new FileReader();
    reader.onload = () => resolve(typeof reader.result === 'string' ? reader.result : null);
    reader.onerror = reader.onabort = () => resolve(null);
    reader.readAsText(file);
  }).catch(() => null);
}

export function OwnFamilyForm({ courtFacts, initialValues, initialState, restoreAsOf, send, show, showStates, cancel, onDraftInput }: {
  courtFacts?: FamilyExport['facts'];
  initialValues?: FamilyFileValues;
  // The first tract's state, from a state on the worked example's map. Georgia when not given.
  initialState?: State;
  restoreAsOf?: string;
  send: (request: WorkerRequest) => Promise<WorkerResponse>;
  show: (reply: Extract<WorkerResponse, { kind: 'own_view' }>, values: FamilyFileValues) => void;
  showStates: (result: StateWorksheet, family: StateFamily, values: FamilyFileValues) => void;
  cancel: () => void;
  onDraftInput?: () => void;
}) {
  const { hash, view } = useRoute(false);
  // The form shows only on the land's own address; there the tab is named for it.
  useEffect(() => {
    if (view === '/') document.title = pageTitle('/', formTitle);
  }, [hash, view]);
  const [holder, setHolder] = useState('');
  const [tract, setTract] = useState('');
  const [share, setShare] = useState('1/1');
  const [death, setDeath] = useState('');
  const [heirs, setHeirs] = useState<Heir[]>([]);
  const [marriages, setMarriages] = useState<Marriage[]>([]);
  const [children, setChildren] = useState<ChildLink[]>([]);
  const [stateLand, setStateLand] = useState<StateFields<string>>(() => ({
    primary: initialState ? { state: initialState, homestead: [] } : firstLand, extra: [], people: [],
  }));
  const [refusal, setRefusal] = useState<FormRefusal>();
  const [error, setError] = useState<string | typeof duplicateMarriage>('');
  const [fileError, setFileError] = useState('');
  const [gedcomFileError, setGedcomFileError] = useState('');
  // sample: the built-in Reed v. Norman file, a Georgia case.
  const [gedcom, setGedcom] = useState<{ ui: GedcomUi; result: Exclude<ReturnType<GedcomUi['parseGedcom']>, { refused: unknown }>; sample: boolean }>();
  // Set by a submit that found problems: from then on each problem shows beside its fields and
  // goes as soon as the field is fixed. attempts moves focus to the first marked field.
  const [checked, setChecked] = useState(false);
  const [attempts, setAttempts] = useState(0);
  const [pending, setPending] = useState<'file' | 'shares'>();
  // While the reader loads, the form stays usable; the status line says it is loading.
  const [gedcomLoading, setGedcomLoading] = useState(false);
  const [electionEras, setElectionEras] = useState<ElectionEra[]>();
  // A widow's election belongs to the widows it was given for, by id. It shows, saves and is sent
  // only while those are still the first holder's qualifying widows, so an answer never passes to
  // a widow nobody asked about, and a row that briefly adds a second widow doesn't erase it.
  const [electionChoice, setElectionChoice] = useState<{ answer: FamilyFileValues['electionAnswer']; widows: string }>(
    { answer: '', widows: '' });

  const [exampleLoads, setExampleLoads] = useState(0);
  const [exampleYear, setExampleYear] = useState('');
  const heading = useRef<HTMLHeadingElement>(null);
  const formRef = useRef<HTMLFormElement>(null);
  const gedcomInput = useRef<HTMLInputElement>(null);
  const gedcomButton = useRef<HTMLButtonElement>(null);
  const gedcomOpener = useRef<HTMLElement | null>(null);
  const election = useRef<HTMLSelectElement>(null);
  const focusedExample = useRef(0);
  const previousEstateStates = useRef<ReturnType<typeof estateStatesByPerson> | undefined>(undefined);
  const previousEstateFacts = useRef<string | undefined>(undefined);
  // Set when a file opens: its answer is checked against the opened family's widows the first time
  // the first holder's status can be read, and dropped unless they are the widows it names.
  const checkOpenedAnswer = useRef(false);
  const busy = pending !== undefined;
  useLayoutEffect(() => { heading.current?.focus(); }, []);
  useEffect(() => {
    let active = true;
    void send({ kind: 'own_begin' }).then((result) => {
      if (!active) return;
      if (result.kind === 'own_started') setElectionEras(result.electionEras);
      else setError('The rules could not load. Reload to try again.');
    }, () => { if (active) setError('The rules could not load. Reload to try again.'); });
    return () => { active = false; };
  }, [send]);

  const people = [{ id: holderId, name: holder.trim() }, ...heirs];
  const personName = (id: string) => id === holderId ? holder.trim() || 'First holder'
    : heirs.find((heir) => heir.id === id)?.name.trim() ?? '';
  const hasOtherState = [stateLand.primary, ...stateLand.extra].some(({ state }) => state !== 'GA');
  const stateWorksheet = hasOtherState || stateLand.extra.length > 0;
  const deceased = [
    { id: holderId, name: personName(holderId) },
    ...heirs.filter(({ evidence }) => evidence === 'died').map(({ id }, index) => ({ id, name: personName(id) || `Heir ${index + 1}` })),
  ];
  const estateStates = useMemo(() => estateStatesByPerson(
    [{ holder: holderId, state: stateLand.primary.state }, ...stateLand.extra], children, marriages,
  ), [stateLand.primary.state, stateLand.extra, children, marriages]);
  useLayoutEffect(() => {
    const before = previousEstateStates.current;
    previousEstateStates.current = estateStates;
    if (before) setStateLand((land) => stateLandAfterEstateStateEdit(land, before, estateStates));
  }, [estateStates]);
  const familyFacts = estateFacts([{ id: holderId, evidence: 'died', day: death }, ...heirs], marriages, children);
  useLayoutEffect(() => {
    const before = previousEstateFacts.current;
    previousEstateFacts.current = familyFacts;
    if (before !== undefined) setStateLand((land) => stateLandAfterEstateFactsEdit(land, before, familyFacts));
  }, [familyFacts]);
  const familyLinks = { heirs, children, marriages };
  const evidenceFor = (id: string) => stateLand.people.find(({ person }) => person === id);
  const changeEvidence = (person: string, change: Omit<StateEvidence<string>, 'person'>) =>
    setStateLand((land) => ({ ...land, people: [
      ...land.people.filter((row) => row.person !== person), { ...evidenceFor(person), ...change, person },
    ] }));
  const changeExtra = (index: number, change: Partial<ExtraLand<string>>) =>
    setStateLand((land) => ({ ...land, extra: land.extra.map((row, i) => i === index ? { ...row, ...change } : row) }));
  const extraNameMissing = (row: ExtraLand<string>) => !row.name.trim();
  const extraShareInvalid = (row: ExtraLand<string>) => !shareParts(row.share) || BigInt(shareParts(row.share)![2]) <= 0n;
  const extraHolderMissing = (row: ExtraLand<string>) => !personName(row.holder);
  const birthInvalid = (value?: string) => !!value && !birthSpan(value).every(isDate);
  const repeated = repeatedMarriage(marriages);
  const duplicateMarriageError = repeated
    ? `${personName(repeated.partner)} and ${personName(repeated.spouse)} are in more than one marriage row. Enter each marriage once.` : '';
  const conflictingSex = sexConflict(marriages);
  const submitError = error === duplicateMarriage ? duplicateMarriageError : error;
  const dates = deathSpan(death);
  // A marriage of the first holder's entered twice blocks her status. A duplicate among the heirs'
  // marriages doesn't touch it, so it can't hide her widow or drop the widow's election.
  const holderDuplicate = repeatedMarriage(marriages.filter(({ partner }) => partner === holderId));
  const status = dates && !holderDuplicate ? ownFamilyStatus({
    decedent: holderId, death: dates, heirs, marriages: holderMarriages(marriages, holderId), children,
    eraNeedsElection: electionEras?.some(({ start, end }) => start <= dates[0] && (!end || dates[1] < end)) ?? false,
  }) : undefined;
  const electionNeeded = (stateLand.primary.state === 'GA' || stateLand.extra.some(({ state }) => state === 'GA'))
    && (status?.electionNeeded ?? false);
  const qualifyingWidowIds = (status?.spouses ?? [])
    .filter(({ sex, status }) => sex === 'F' && status === 'survives')
    .map(({ id }) => id).sort();
  const widowKey = qualifyingWidowIds.length ? JSON.stringify(qualifyingWidowIds) : '';
  const electionAnswer = widowKey && electionChoice.widows === widowKey ? electionChoice.answer : '';
  const statusKnown = status !== undefined;

  // Every problem with what was typed, by the fields it is about, read from the fields as they are
  // now. The form skips the browser's own check, which would stop at the first empty field.
  const shareFraction = shareParts(share);
  const shareOk = !!shareFraction && BigInt(shareFraction[2]) > 0n;
  const problems = {
    names: !holder.trim() || !tract.trim() ? 'Enter a name or role for the first holder and a name for the tract.' : '',
    heirNames: heirs.some(({ name }) => !name.trim()) ? 'Enter a name or role for each heir.' : '',
    death: dates ? '' : deathDateMessage,
    share: shareOk ? '' : shareMessage,
    extraLand: stateLand.extra.some((row) => extraNameMissing(row) || extraShareInvalid(row) || extraHolderMissing(row))
      ? 'Enter a name, a first holder and a share for each tract.' : '',
    birth: hasOtherState && stateLand.people.some(({ born }) => birthInvalid(born))
      ? 'Enter a birth year or a date in YYYY-MM-DD.' : '',
    evidence: heirs.some(({ evidence, day }) => !evidence || !/^\d{4}-\d{2}-\d{2}$/.test(day))
      ? 'Choose the survival evidence and its date for each heir.' : '',
    marriages: [
      ...(marriages.some(({ spouse, sex }) => !spouse || !sex) ? ['Choose the surviving spouse and their sex for each marriage.'] : []),
      ...(marriages.some(({ partner, spouse }) => spouse && partner === spouse) ? ['A marriage needs two different people.'] : []),
      ...(conflictingSex && !duplicateMarriageError ? [`Choose the same sex for ${personName(conflictingSex)} in each marriage.`] : []),
    ].join(' '),
    children: [
      ...(children.some(({ child, parent }) => !child || !parent) ? ['Choose the child and the parent for each child link.'] : []),
      // The same limits and words as a family file, a GEDCOM file or a family link (family-limits.ts).
      ...[familyShapeProblem(holderId, heirs.length, marriages.length, children.filter(({ child, parent }) => child && parent))]
        .filter((problem): problem is string => !!problem),
    ].join(' '),
  };
  type Problem = keyof typeof problems;
  const hasProblems = Object.values(problems).some(Boolean);
  const problemNote = (key: Problem) => checked && problems[key]
    ? <p class="own-error" id={`own-error-${key}`} role="alert"><span aria-hidden="true">! </span>{problems[key]}</p> : null;
  const marked = (bad: boolean, key: Problem) => checked && bad && problems[key]
    ? { 'aria-invalid': true as const, 'aria-describedby': `own-error-${key}` } : {};

  // The heirs a refusal block could mean, by the name the block shows. Two heirs can share a
  // name, so each case below picks among them.
  function named(about?: string) {
    return about ? heirs.filter(({ name }) => name.trim() === about) : [];
  }

  function refusalField(code: string, about?: string) {
    switch (code) {
      case 'inheritance_unconfirmed':
      case 'child_not_eligible': {
        const candidates = people.filter(({ name }) => !!about && name.trim() === about);
        const link = children.find(({ child, parent, eligible }) => child && parent && eligibilityRefusal(eligible) === code
          && (!candidates.length || candidates.some(({ id }) => id === child)));
        return link ? `eligibility-${link.id}` : undefined;
      }
      case 'election_unknown':
        // The form asks the election only for the first holder's death.
        return electionNeeded && (refusal?.detail?.death ?? holderId) === holderId ? 'election' : undefined;
      case 'spouse_not_covered': {
        const spouse = status?.spouses.find(({ status }) => status === 'survives');
        const marriage = marriages.find(({ spouse: id, partner }) => id === spouse?.id && partner === holderId);
        return marriage ? `spouse-sex-${marriage.id}` : undefined;
      }
      case 'survivorship_unclear': {
        const unclear = status ? [...status.spouses, ...status.descendants].filter(({ status }) => status === 'unclear') : [];
        const candidates = named(about);
        // Prefer the named heir the form also sees as unclear. The form reads only a range's
        // first day, so an heir whose death range spans the holder's death can look predeceased
        // here: then the name alone picks the field.
        const heir = unclear.find(({ id }) => !candidates.length || candidates.some((candidate) => candidate.id === id))
          ?? candidates[0];
        return heir ? `evidence-date-${heir.id}` : 'death';
      }
      case 'no_death_date':
      case 'era_span':
      case 'no_era':
        return 'death';
      case 'share_arithmetic_out_of_range':
      case 'tract_over_one':
        return 'share';
      case 'bad_value':
        return refusal?.call === 'add_holding' ? 'share' : undefined;
    }
  }

  const fieldName = refusal?.reasons.map(({ code, about }) => refusalField(code, about)).find(Boolean);

  function focusField(name: string) {
    const field = formRef.current?.elements.namedItem(name);
    if (field instanceof HTMLElement) {
      field.focus({ preventScroll: true });
      field.scrollIntoView({ block: 'center', behavior: 'instant' });
    }
  }

  useLayoutEffect(() => {
    if (error === duplicateMarriage && !duplicateMarriageError) setError('');
  }, [error, duplicateMarriageError]);

  useLayoutEffect(() => {
    if (!attempts) return;
    const field = formRef.current?.querySelector<HTMLElement>('[aria-invalid="true"]');
    if (!field) return;
    field.focus({ preventScroll: true });
    field.scrollIntoView({ block: 'center', behavior: 'instant' });
  }, [attempts]);


  useLayoutEffect(() => {
    // A file that names someone other than the opened family's widows keeps no answer, so the answer
    // can't pass to that person if they become a widow later.
    if (!checkOpenedAnswer.current || !statusKnown) return;
    checkOpenedAnswer.current = false;
    if (electionChoice.widows !== widowKey) setElectionChoice({ answer: '', widows: '' });
  }, [statusKnown, widowKey, electionChoice]);

  useLayoutEffect(() => {
    if (focusedExample.current === exampleLoads || !election.current) return;
    election.current.focus();
    focusedExample.current = exampleLoads;
  }, [exampleLoads, electionNeeded]);

  // Every picker's people, built once for each list of names (person-choices.ts).
  const namesKey = JSON.stringify(people.map(({ id, name }) => [id, name.trim()]));
  const withHolder = useMemo(() => personChoices(people), [namesKey]);
  const heirChoices = useMemo(() => personChoices(heirs), [namesKey]);
  const options = (includeHolder: boolean) => <PersonOptions choices={includeHolder ? withHolder : heirChoices} />;

  function changeLink(id: string, change: Partial<ChildLink>) {
    setChildren(children.map((link) => link.id === id ? { ...link, eligible: '', ...change } : link));
    // A card naming the child a link used to point at would now be wrong.
    if (change.child !== undefined || change.parent !== undefined) setRefusal(undefined);
    if (change.child !== undefined || change.parent !== undefined) clearCompleteLists();
  }

  // The people in each marriage row that names both of them. A row whose spouse isn't chosen yet
  // records no marriage, so adding or removing it changes no estate answer.
  function inMarriages(rows: readonly Pick<Marriage, 'partner' | 'spouse'>[]) {
    return rows.flatMap(({ partner, spouse }) => partner && spouse ? [partner, spouse] : []);
  }

  function clearCompleteLists() {
    setStateLand((land) => ({ ...land, people: land.people.map((row) => withoutAnswers(row, ['complete'])) }));
  }

  function clearConsent(person: string) {
    setChildren((links) => links.map((link) => link.child === person || link.parent === person
      ? { ...link, eligible: '' } : link));
  }

  function currentFamilyValues() {
    // The answer and the widows it was given for, so it opens only for them. While the first
    // holder's status can't be read (a date being typed, one of her marriages entered twice), the
    // answer is kept with the widows it was chosen for, as long as each is still an heir.
    const chosenWidows = electionChoice.widows ? JSON.parse(electionChoice.widows) as string[] : [];
    const keepChosen = chosenWidows.length > 0 && chosenWidows.every((id) => heirs.some((heir) => heir.id === id));
    const saved = statusKnown
      ? { answer: electionAnswer, widows: qualifyingWidowIds }
      : { answer: keepChosen ? electionChoice.answer : '', widows: chosenWidows };
    return saveFamilyValues({ holder, tract, share, death, heirs, marriages, children, election: saved,
      ...(stateWorksheet ? { stateLand: { ...stateLand, people: hasOtherState ? stateLand.people : [] } } : {}) });
  }

  function saveFamilyFile() {
    try {
      const text = serializeFamilyFile(currentFamilyValues());
      const url = URL.createObjectURL(new Blob([text], { type: 'application/json' }));
      const anchor = document.createElement('a');
      anchor.href = url;
      anchor.download = 'every-heir-family.json';
      anchor.hidden = true;
      document.body.append(anchor);
      try { anchor.click(); }
      finally {
        anchor.remove();
        setTimeout(() => URL.revokeObjectURL(url), 1000);
      }
      setFileError('');
    } catch (error) {
      setFileError(error instanceof Error ? error.message : 'This family could not be saved.');
    }
  }

  async function openFamilyFile(input: HTMLInputElement) {
    const file = input.files?.[0];
    input.value = '';
    if (!file || busy) return;
    setPending('file');
    setFileError('');
    try {
      // Checked before the file is read, so a huge file never reaches the page's memory.
      if (file.size > familyLimits.fileBytes) throw new Error(fileSizeRefusal);
      const text = await readFamilyText(file);
      if (!input.isConnected) return;
      if (text === null) throw new Error('This file could not be read.');
      const problem = loadFamilyFile(parseFamilyFile(text));
      if (problem) throw new Error(problem);
    } catch (error) {
      setFileError(error instanceof Error ? error.message : 'This file could not be read.');
    } finally {
      setPending(undefined);
    }
  }

  // Opens a family from a file, a GEDCOM file or a link, or says in words why it can't. A family
  // file or link with no state land is a Georgia family. A GEDCOM file names no state, so its family
  // is given landState: the state the land was in before the import. The sample is given none, as
  // the Georgia case it is.
  function loadFamilyFile(values: FamilyFileValues, landState?: State): string | undefined {
    const problem = familyValuesProblem(values);
    if (problem) return problem;
    const opened = openFamilyValues(values, openedIds());
    const { answer, widows } = opened.election;
    // The opened answers belong to the opened tracts and links.
    previousEstateStates.current = undefined;
    // The opened family's own facts, so reopening the same file, which changes no fact, still has a
    // key the next edit is compared against.
    previousEstateFacts.current = estateFacts([{ id: holderId, evidence: 'died', day: opened.death }, ...opened.heirs],
      opened.marriages, opened.children);
    setHolder(opened.holder);
    setTract(opened.tract);
    setShare(opened.share);
    setDeath(opened.death);
    setHeirs(opened.heirs);
    setMarriages(opened.marriages);
    setChildren(opened.children);
    setStateLand(opened.stateLand ?? { primary: landState ? { state: landState, homestead: [] } : firstLand, extra: [], people: [] });
    setElectionChoice({ answer, widows: widows.length ? JSON.stringify(widows) : '' });
    checkOpenedAnswer.current = widows.length > 0;
    focusedExample.current = 0;
    setExampleLoads(0);
    setExampleYear('');
    setRefusal(undefined);
    setError('');
    setChecked(false);
    setFileError('');
    setGedcomFileError('');
    onDraftInput?.();
  }

  useLayoutEffect(() => {
    // A link's family was checked when the link was opened (family-link.ts).
    if (initialValues) loadFamilyFile(initialValues);
  }, [initialValues]);

  function pickGedcom(opener: Element | null) {
    if (gedcomLoading) return;
    gedcomOpener.current = opener instanceof HTMLElement ? opener : gedcomButton.current;
    gedcomInput.current?.click();
  }

  function openGedcomFile(input: HTMLInputElement) {
    const file = input.files?.[0];
    input.value = '';
    if (!file) return;
    // Checked before the file is read or parsed, the same limit as a family file.
    if (file.size > familyLimits.fileBytes) setGedcomFileError(fileSizeRefusal);
    else void openGedcom(input, () => file.text());
  }

  // Opens a picked file, or the sample, in the review. alive is in the form while the form is open.
  async function openGedcom(alive: Element, text: (ui: GedcomUi) => string | Promise<string>, sample = false) {
    if (busy || gedcom || gedcomLoading) return;
    setGedcomLoading(true);
    setGedcomFileError('');
    // A page left open across a deploy can ask for a chunk the host no longer has; a reload fixes it.
    let problem = 'The family tree reader could not load. Save your family file, reload the page and try again.';
    try {
      const ui = await loadGedcomUi();
      problem = 'This GEDCOM file could not be read.';
      const result = ui.parseGedcom(await text(ui));
      if (!alive.isConnected) return;
      if (!('refused' in result)) {
        setGedcom({ ui, result, sample });
        return;
      }
      problem = ui.refusalText(result.refused[0]);
    } catch {
      if (!alive.isConnected) return;
    } finally {
      if (alive.isConnected) setGedcomLoading(false);
    }
    // It failed: say why. Focus goes back where the import started only if it is still there, on
    // the page itself, or among the import buttons: someone who moved on to a field keeps their
    // place. A menu's button goes with its menu, so the import button stands in.
    setGedcomFileError(problem);
    const opener = gedcomOpener.current;
    const active = document.activeElement;
    if (!active || active === document.body || active === opener || gedcomButton.current?.parentElement?.contains(active)) {
      (opener?.isConnected ? opener : gedcomButton.current)?.focus();
    }
    gedcomOpener.current = null;
  }

  function closeGedcomReview() {
    setGedcom(undefined);
    (gedcomOpener.current ?? gedcomButton.current)?.focus();
    gedcomOpener.current = null;
  }

  function loadCourtExample(example: ReturnType<typeof courtExample>) {
    if (!example) return;
    setHolder(example.holder);
    setTract(example.tract);
    setShare(example.share);
    setDeath(example.death);
    setStateLand({ primary: firstLand, extra: [], people: [] });
    setHeirs(example.heirs);
    setMarriages(example.marriages.map(({ spouse, sex }, index) => ({ id: `marriage-${index}`, partner: holderId, spouse, sex: sex ?? '' })));
    // These court records identify the linked children as heirs.
    setChildren(example.children.map(({ child }, index) => ({ id: `child-${index}`, child, parent: holderId, eligible: 'yes' })));
    setElectionChoice({ answer: '', widows: '' });
    setRefusal(undefined);
    setError('');
    setChecked(false);
    setFileError('');
    setExampleYear(courtExampleYear(example.death));
    setExampleLoads((count) => count + 1);
  }

  async function workOutShares(asofFromLink?: string) {
    // An import still loading would open its review over the settling family, and then be lost.
    if (busy || !electionEras || gedcomLoading) return;
    setFileError('');
    setRefusal(undefined);
    setError('');
    const tractName = tract.trim();
    // One block for each child link not answered yes, naming the child, shown beside them.
    const unconfirmed = children.flatMap(({ child, parent, eligible }) => {
      const code = child && parent ? eligibilityRefusal(eligible) : undefined;
      if (!code) return [];
      const { reason, fix } = refusalCopy(code) ?? { reason: '', fix: '' };
      const who = personName(child);
      return [{ code, reason, fix, ...(who ? { about: who } : {}) }];
    });
    if (unconfirmed.length) {
      const [first] = unconfirmed;
      setRefusal({ kind: 'refused', code: first.code, reason: first.reason, fix: first.fix, reasons: unconfirmed,
        detail: { message: first.reason, death: null, codes: unconfirmed.map(({ code }) => code) } });
    }
    // Each problem shows beside its fields, and a duplicate marriage has its own alert beside the
    // marriages; either blocks the submit.
    if (hasProblems || !dates || !shareFraction || duplicateMarriageError) {
      setChecked(true);
      setAttempts((count) => count + 1);
      if (!hasProblems) setError(duplicateMarriage);
      return;
    }
    // Marks show again only after the next submit that finds a problem.
    setChecked(false);
    if (unconfirmed.length) return;

    setPending('shares');
    try {
      const values = currentFamilyValues();
      // The engine sees each heir by its row, so a family settles the same way however it was entered.
      const engineId = rowOrderIds(heirs, holderId);
      const steps: OwnStep[] = [
        { call: 'add_person', args: { id: holderId, died: dates, name: holder.trim(),
          spouse_election: electionNeeded ? electionAnswer || null : null } },
        { call: 'add_holding', args: { person: holderId, tract: tractId, tract_name: tractName,
          num: BigInt(shareFraction[1]), den: BigInt(shareFraction[2]) } },
        ...heirs.map((heir): OwnStep => ({ call: 'add_person', args: { id: engineId(heir.id), name: heir.name.trim(),
          sex: marriages.find(({ spouse }) => spouse === heir.id)?.sex || null, ...heirLife(heir),
        } })),
        ...marriageCalls(marriages.map((row) => ({ ...row, partner: engineId(row.partner), spouse: engineId(row.spouse) }))),
        ...children.map(({ child, parent }): OwnStep => ({ call: 'add_child', args: { child: engineId(child), parent: engineId(parent) } })),
      ];
      if (stateWorksheet) {
        // The state engine sees the same row ids as the steps, so the form's own answers, keyed by
        // the form's ids, are read through them.
        const formId = new Map(heirs.map(({ id }) => [engineId(id), id]));
        const homestead = (land: StateFields<string>['primary']) => Object.fromEntries(land.homestead
          .filter(({ person }) => deceased.some(({ id }) => id === person)).map(({ person, answer }) => [engineId(person), answer]));
        const family: StateFamily = {
          people: steps.flatMap((step) => {
            if (step.call !== 'add_person') return [];
            const entered = hasOtherState ? evidenceFor(formId.get(step.args.id) ?? step.args.id) : undefined;
            return [{ ...step.args, descendants_complete: entered?.complete,
              special_rights_resolved: entered?.rights, alabama_parents_complete: entered?.parents,
              alabama_survival_confirmed: entered?.survival,
              ...(entered?.born ? { born: birthSpan(entered.born) } : {}) }];
          }),
          children: steps.flatMap((step) => step.call === 'add_child' ? [step.args] : []),
          marriages: steps.flatMap((step) => step.call === 'add_marriage' ? [step.args] : []),
          holdings: [
            { person: holderId, tract: tractId, tract_name: tractName, num: BigInt(shareFraction[1]), den: BigInt(shareFraction[2]),
              state: stateLand.primary.state, homestead: homestead(stateLand.primary) },
            ...stateLand.extra.map((land, index) => {
              const [, num, den] = shareParts(land.share)!;
              return { person: engineId(land.holder), tract: `tract-${index + 2}`, tract_name: land.name.trim(), num: BigInt(num), den: BigInt(den),
                state: land.state, homestead: homestead(land) };
            }),
          ],
        };
        const asof = [dates[1], ...heirs.filter(({ evidence }) => evidence === 'died').map(({ day, dayTo }) => dayTo ?? day)].sort().at(-1)!;
        let result = await send({ kind: 'state_worksheet', family, asof });
        // Georgia land alone opens on its last settled death, as one Georgia tract does, with a
        // later death that is not worked out named beside its owners.
        if (!hasOtherState && result.kind === 'state_worksheet') {
          const opening = openingAsOf(result.worksheet.settled.map((person) => ({ person })), { id: holderId, died: dates },
            heirs.map((heir) => ({ ...heir, id: engineId(heir.id) })));
          if (opening < asof) result = await send({ kind: 'state_worksheet', family, asof: opening });
        }
        if (result.kind === 'state_read_refused') {
          setError(refusalCopy(result.codes[0])?.reason ?? result.messages[0] ?? 'Check the family facts and try again.');
          return;
        }
        if (result.kind !== 'state_worksheet') throw new Error('View failed.');
        showStates(result.worksheet, family, values);
        return;
      }
      if ((await send({ kind: 'own_begin' })).kind !== 'own_started') throw new Error('Start failed.');
      const stepRefusal = await runOwnSteps(send, steps);
      if (stepRefusal) { setRefusal(stepRefusal); return; }
      // Every death that holds a share is settled in date order: the first holder's, then each
      // heir's who inherited and died later. The first refusal stops the rest.
      const settledReply = await send({ kind: 'own_call', step: { call: 'settle_all' } });
      if (settledReply.kind === 'refused') { setRefusal({ ...settledReply, call: 'settle_all' }); return; }
      if (settledReply.kind !== 'own_step') throw new Error('Settlement failed.');
      if (!('settled' in settledReply.outcome)) throw new Error('Settlement failed.');
      // A refused first death stops here. A later refused death stops only the deaths after it:
      // the land opens on the settled ones and names the stopped death, as a court family does.
      if (settledReply.refusal && !settledReply.outcome.settled.length) {
        setRefusal({ ...settledReply.refusal, call: 'settle_all' });
        return;
      }
      // Open on the owners after the last settled death, as a court family opens on its latest date.
      const asof = openingAsOf(settledReply.outcome.settled, { id: holderId, died: dates },
        heirs.map((heir) => ({ ...heir, id: engineId(heir.id) })));
      const readRefusal = await runOwnSteps(send, [{ call: 'holdings', args: { tract: tractId, as_of: asof } }]);
      if (readRefusal) { setRefusal(readRefusal); return; }
      const result = await send({ kind: 'own_view', asof, commit: true });
      if (result.kind === 'refused') { setRefusal(result); return; }
      if (result.kind !== 'own_view') throw new Error('View failed.');
      // A link's date opens the land only inside this family's own dates, the years its slider
      // reaches. Any other date opens on the latest settled death, as the form does.
      if (asofFromLink && asofFromLink !== asof && linkedDateFits(result.facts, result.deaths, asofFromLink, true)) {
        const dated = await send({ kind: 'own_view', asof: asofFromLink });
        if (dated.kind === 'own_view') { show({ ...result, snapshot: dated.snapshot }, values); return; }
      }
      show(result, values);
    } catch {
      setError('The family could not be worked out. Your entered facts are still here.');
    } finally {
      setPending(undefined);
    }
  }

  const restored = useRef(false);
  useEffect(() => {
    // The file fields and the rules must both be ready before the normal submit path can read them.
    if (!restoreAsOf || !electionEras || !holder || restored.current) return;
    restored.current = true;
    void workOutShares(restoreAsOf);
  }, [restoreAsOf, electionEras, holder]);

  const title = formTitle;
  const menu = view === '/' && createPortal(<CommandMenu
    families={[{ label: title, run: () => heading.current?.focus() }]}
    actions={[
      ...(!busy ? [{ label: 'Land', arrow: true, run: cancel }] : []),
      ...(!busy ? [{ label: importGedcomLabel, run: () => pickGedcom(document.activeElement) }] : []),
      { label: 'Court check', arrow: true, run: () => goTo('#/check') },
      { label: 'For judges', arrow: true, run: () => goTo('#/judge') },
      { label: 'Under the hood', arrow: true, run: () => goTo('#/judge?section=under-the-hood') },
    ]} />, document.querySelector('#command-menu')!);

  return <article class="own-family" data-busy={busy || undefined}>
    {menu}
    <h1 ref={heading} tabIndex={-1}>{title}</h1>
    {hasOtherState ? <p role="note">Stop if someone who died signed a will. Ask a lawyer. Not legal advice.</p> : <WillNotice />}
    <PrivacyNotice />
    {exampleYear && <p>{`Filled from the ${exampleYear} court record. ${
      electionNeeded ? "Answer the widow's election, then work out shares." : 'Work out shares.'
    }`}</p>}
    {/* A pick in a select fires input, then change, and each select keeps its value in its change
        handler. A redraw between the two puts the select back to its old value, so the form marks a
        draft for a select on its change: the first pick on a form opened from a link once fell back
        to Georgia. */}
    <form ref={formRef} autoComplete="off" noValidate
      onInput={(event) => { if (!(event.target instanceof HTMLSelectElement)) { setFileError(''); onDraftInput?.(); } }}
      onChange={(event) => { if (event.target instanceof HTMLSelectElement) { setFileError(''); onDraftInput?.(); } }}
      onSubmit={(event) => {
        event.preventDefault();
        void workOutShares();
      }}>
      <div class="own-actions">
        {courtFacts && <button type="button" disabled={busy} onClick={() => loadCourtExample(courtExample(courtFacts))}>
          Try the 1899 court death
        </button>}
        {roachExample && <button type="button" disabled={busy} onClick={() => loadCourtExample(roachExample)}>
          Try the {courtExampleYear(roachExample.death)} court death
        </button>}
        <button type="button" disabled={busy} onClick={saveFamilyFile} aria-describedby="own-file-note">Save family file</button>
      </div>
      <p id="own-file-note" class="own-file-note">This file lists your family's owners. Keep it private, and share it only with your lawyer.</p>
      <div class="own-actions own-open-files">
        <label>Open family file <input type="file" accept=".json,application/json" disabled={busy}
          onInput={(event) => event.stopPropagation()}
          onChange={(event) => { void openFamilyFile(event.currentTarget); }} /></label>
        <button type="button" ref={gedcomButton} disabled={busy} onClick={(event) => pickGedcom(event.currentTarget)}>
          {importGedcomLabel}
        </button>
        {/* The Reed v. Norman court family as a family tree program saves it (web/scripts/reed-gedcom.py). */}
        <button type="button" disabled={busy} onClick={(event) => {
          gedcomOpener.current = event.currentTarget;
          void openGedcom(event.currentTarget, (ui) => ui.sampleGedcom, true);
        }}>
          {sampleGedcomLabel}
        </button>
      </div>
      <p class="own-status" role="status">{gedcomLoading ? 'Loading the family tree reader' : ''}</p>
      {gedcomFileError && <p role="alert">{gedcomFileError}</p>}
      {fileError && <p role="alert">{fileError}</p>}
      <fieldset disabled={busy}>
        <legend>Land and first holder</legend>
        <div class="own-fields">
          <label>First holder <input value={holder} required maxLength={familyFieldLimits.name} {...privateText}
            {...marked(!holder.trim(), 'names')} onInput={(event) => { setHolder(event.currentTarget.value); clearConsent(holderId); setRefusal(undefined); }} /></label>
          <label>Tract name <input name="tract" value={tract} required maxLength={familyFieldLimits.name} {...privateText}
            {...marked(!tract.trim(), 'names')} onInput={(event) => setTract(event.currentTarget.value)} /></label>
          <label>First holder share <input name="share" value={share} required maxLength={familyFieldLimits.share} {...privateText}
            {...marked(true, 'share')} onInput={(event) => setShare(event.currentTarget.value)} /></label>
          <label>Date of death or range <input name="death" value={death} required maxLength={familyFieldLimits.death} placeholder="YYYY-MM-DD or two dates"
            {...privateText} {...marked(true, 'death')} onInput={(event) => {
              const next = event.currentTarget.value;
              setDeath(next);
              setStateLand((land) => stateLandAfterDeathEdit(land, holderId, dates, deathSpan(next)));
              setRefusal(undefined);
            }} /></label>
          <StateLandFields value={stateLand.primary} people={deceased}
            change={(primary) => setStateLand((land) => ({ ...land, primary }))} />
          {hasOtherState && <>
            <label>Birth year or date <input value={evidenceFor(holderId)?.born ?? ''} maxLength={10} {...privateText}
              {...marked(birthInvalid(evidenceFor(holderId)?.born), 'birth')}
              onInput={(event) => changeEvidence(holderId, { born: event.currentTarget.value.trim() || undefined })} /></label>
            <CompleteChildren name={personName(holderId)} value={evidenceFor(holderId)?.complete}
              change={(complete) => changeEvidence(holderId, { complete })} />
            <EstateQuestions name={personName(holderId)} states={estateStates.get(holderId)} value={evidenceFor(holderId)}
              family={familyLinks} change={(answer, value) => changeEvidence(holderId, { [answer]: value })} />
          </>}
        </div>
        {problemNote('names')}
        {problemNote('death')}
        {problemNote('share')}
      </fieldset>
      {stateLand.extra.map((row, index) => <fieldset class="own-tract" disabled={busy} key={index}>
        <legend>Tract {index + 2}</legend>
        <div class="own-fields">
          <label>Tract name <input required maxLength={familyFieldLimits.name} value={row.name} {...privateText}
            {...marked(extraNameMissing(row), 'extraLand')} onInput={(event) => changeExtra(index, { name: event.currentTarget.value })} /></label>
          <label>First holder <select required value={row.holder} {...marked(extraHolderMissing(row), 'extraLand')}
            onChange={(event) => changeExtra(index, { holder: event.currentTarget.value })}>
            <option value="">Choose a person</option>
            {people.map(({ id }) => <option value={id} key={id}>{personName(id) || 'Unnamed heir'}</option>)}
          </select></label>
          <label>First holder share <input required value={row.share} maxLength={familyFieldLimits.share}
            {...marked(extraShareInvalid(row), 'extraLand')} onInput={(event) => changeExtra(index, { share: event.currentTarget.value })} /></label>
          <StateLandFields value={row} people={deceased} change={(change) => changeExtra(index, change)} />
        </div>
        <button type="button" onClick={() => setStateLand((land) => ({ ...land, extra: land.extra.filter((_, i) => i !== index) }))}>Remove tract</button>
      </fieldset>)}
      {problemNote('extraLand')}
      <div class="own-actions"><button type="button" disabled={busy} onClick={() =>
        setStateLand((land) => ({ ...land, extra: [...land.extra, { ...firstLand, name: '', share: '1/1', holder: holderId }] }))}>
        Add a tract
      </button></div>
      <fieldset disabled={busy}>
        <legend>Heirs</legend>
        {heirs.map((heir, index) => {
          const update = (change: Partial<Heir>) =>
            setHeirs((entries) => entries.map((entry) => entry.id === heir.id ? { ...entry, ...change } : entry));
          const name = heir.name.trim() || `Heir ${index + 1}`;
          const updateEvidence = (evidence: Heir['evidence'], day: string) => {
            const before = heir.evidence === 'died' ? [heir.day, heir.dayTo ?? heir.day] as const : undefined;
            const after = evidence === 'died' ? [day, day] as const : undefined;
            update({ evidence, day, dayTo: undefined });
            setStateLand((land) => stateLandAfterDeathEdit(land, heir.id, before, after));
            setRefusal(undefined);
          };
          return <fieldset class="own-row" key={heir.id}>
            <legend>Heir {index + 1}</legend>
            <div class="own-fields">
              <label>Name or role <input required maxLength={familyFieldLimits.name} value={heir.name} {...privateText}
                {...marked(!heir.name.trim(), 'heirNames')} onInput={(event) => { update({ name: event.currentTarget.value }); clearConsent(heir.id); setRefusal(undefined); }} /></label>
              <label>Survival evidence <select required value={heir.evidence} {...marked(!heir.evidence, 'evidence')}
                onChange={(event) => updateEvidence(event.currentTarget.value as Heir['evidence'], heir.day)}>
                <option value="">Choose evidence</option><option value="alive">Known alive on</option><option value="died">Died on</option>
              </select></label>
              <label>Evidence date <input name={`evidence-date-${heir.id}`} type="date" required value={heir.day}
                {...marked(!/^\d{4}-\d{2}-\d{2}$/.test(heir.day), 'evidence')} min="0001-01-01" max="9999-12-31"
                onInput={(event) => updateEvidence(heir.evidence, event.currentTarget.value)} /></label>
              {hasOtherState && <>
                <label>Birth year or date <input value={evidenceFor(heir.id)?.born ?? ''} maxLength={10}
                  {...marked(birthInvalid(evidenceFor(heir.id)?.born), 'birth')}
                  onInput={(event) => changeEvidence(heir.id, { born: event.currentTarget.value.trim() || undefined })} /></label>
                <CompleteChildren name={name} value={evidenceFor(heir.id)?.complete}
                  change={(complete) => changeEvidence(heir.id, { complete })} />
                {heir.evidence === 'died' && <EstateQuestions name={name} states={estateStates.get(heir.id)}
                  value={evidenceFor(heir.id)} family={familyLinks}
                  change={(answer, value) => changeEvidence(heir.id, { [answer]: value })} />}
              </>}
            </div>
            {heir.evidence === 'died' && heir.dayTo && <p class="own-range" data-death-range>
              Died between {dateText(heir.day)} and {dateText(heir.dayTo)}, as the record gives it. Changing the date makes it exact.
            </p>}
            <button type="button" onClick={() => {
              setHeirs(heirs.filter(({ id }) => id !== heir.id));
              setRefusal(undefined);
              setMarriages(marriages.filter(({ partner, spouse }) => spouse !== heir.id && partner !== heir.id));
              const married = inMarriages(marriages.filter(({ partner, spouse }) => partner === heir.id || spouse === heir.id));
              if (married.length) setStateLand((land) => stateLandAfterMarriageEdit(land, married));
              setChildren(children.filter(({ child, parent }) => child !== heir.id && parent !== heir.id));
              if (children.some(({ child, parent }) => child === heir.id || parent === heir.id)) clearCompleteLists();
              setStateLand((land) => ({ ...land, people: land.people.filter(({ person }) => person !== heir.id),
                primary: { ...land.primary, homestead: land.primary.homestead.filter(({ person }) => person !== heir.id) },
                extra: land.extra.map((row) => ({ ...row, holder: row.holder === heir.id ? '' : row.holder,
                  homestead: row.homestead.filter(({ person }) => person !== heir.id) })) }));
            }}>Remove heir</button>
          </fieldset>;
        })}
        {problemNote('heirNames')}
        {problemNote('evidence')}
        {problemNote('birth')}
        {heirs.length >= familyLimits.heirs && <p class="own-hint" id="own-heirs-full">{familySizeRefusal}</p>}
        <button type="button" disabled={heirs.length >= familyLimits.heirs}
          aria-describedby={heirs.length >= familyLimits.heirs ? 'own-heirs-full' : undefined}
          onClick={() => setHeirs([...heirs, { id: crypto.randomUUID(), name: '', evidence: '', day: '' }])}>Add an heir</button>
      </fieldset>
      <fieldset disabled={busy || !heirs.length}>
        <legend>Marriages</legend>
        {/* A disabled section says why, so its buttons aren't a dead end. */}
        {!heirs.length && <p class="own-hint" id="own-marriages-hint">Add an heir first.</p>}
        {marriages.map((entry, index) => {
          const update = (change: Partial<Marriage>) => {
            setMarriages(marriages.map((row) => row.id === entry.id ? { ...row, ...change } : row));
            if (change.partner !== undefined || change.spouse !== undefined || change.sex !== undefined) {
              const after = { ...entry, ...change };
              setStateLand((land) => stateLandAfterMarriageEdit(land, inMarriages([entry, after])));
            }
            // A card naming a spouse or a field from the old marriage would now be wrong.
            if (change.partner !== undefined || change.spouse !== undefined || change.sex !== undefined) setRefusal(undefined);
          };
          return <fieldset class="own-row" key={entry.id}>
            <legend>Marriage {index + 1}</legend>
            <div class="own-fields">
              <label>Married to <select name={`married-to-${entry.id}`} required value={entry.partner}
                onChange={(event) => update({ partner: event.currentTarget.value })}>
                {/* The first holder is the default, so it shows before the name is typed. A holder
                    and an heir with the same name are numbered, as in the parent picker. */}
                {holder.trim() ? options(true) : <><option value={holderId}>First holder</option>{options(false)}</>}
              </select></label>
              <label>Surviving spouse <select required value={entry.spouse}
                {...marked(!entry.spouse || entry.partner === entry.spouse, 'marriages')} onChange={(event) => update({ spouse: event.currentTarget.value, sex: '' })}>
                <option value="">Choose a person</option>{options(false)}
              </select></label>
              <label>Spouse's sex <select name={`spouse-sex-${entry.id}`} required value={entry.sex}
                {...marked(!entry.sex || entry.spouse === conflictingSex, 'marriages')} onChange={(event) => update({ sex: event.currentTarget.value as Marriage['sex'] })}>
                <option value="">Choose sex</option><option value="F">Female</option><option value="M">Male</option>
              </select></label>
            </div>
            <button type="button" onClick={() => {
              setMarriages(marriages.filter(({ id }) => id !== entry.id));
              setStateLand((land) => stateLandAfterMarriageEdit(land, inMarriages([entry])));
              setRefusal(undefined);
            }}>Remove marriage</button>
          </fieldset>;
        })}
        {!fileError && duplicateMarriageError && <p role="alert">{duplicateMarriageError}</p>}
        {problemNote('marriages')}
        {marriages.length >= familyLimits.marriages && <p class="own-hint" id="own-marriages-full">{familySizeRefusal}</p>}
        <button type="button" disabled={marriages.length >= familyLimits.marriages}
          aria-describedby={!heirs.length ? 'own-marriages-hint' : marriages.length >= familyLimits.marriages ? 'own-marriages-full' : undefined}
          onClick={() => setMarriages([...marriages, { id: crypto.randomUUID(), partner: holderId, spouse: '', sex: '' }])}>Add a marriage</button>
      </fieldset>
      <fieldset disabled={busy || !heirs.length}>
        <legend>Children</legend>
        {!heirs.length && <p class="own-hint" id="own-children-hint">Add an heir first.</p>}
        {children.map((link, index) => <fieldset class="own-row" key={link.id}>
          <legend>Child link {index + 1}</legend>
          <div class="own-fields">
            <label>Child <select required value={link.child} {...marked(!link.child, 'children')}
              onChange={(event) => changeLink(link.id, { child: event.currentTarget.value })}>
              <option value="">Choose a person</option>{options(true)}
            </select></label>
            <label>Parent <select required value={link.parent} {...marked(!link.parent, 'children')}
              onChange={(event) => changeLink(link.id, { parent: event.currentTarget.value })}>
              <option value="">Choose a person</option>{options(true)}
            </select></label>
          </div>
          {link.child && link.parent && <label class="own-eligibility">{childEligibility.question(
            people.find(({ id }) => id === link.child)?.name.trim() ?? 'this child',
            people.find(({ id }) => id === link.parent)?.name.trim() ?? 'this parent',
          )}<select name={`eligibility-${link.id}`} value={link.eligible}
            onChange={(event) => changeLink(link.id, { eligible: event.currentTarget.value as ChildLink['eligible'] })}>
              <option value="">Choose yes or no</option><option value="yes">Yes</option><option value="no">No</option>
            </select></label>}
          <button type="button" onClick={() => {
            setChildren(children.filter(({ id }) => id !== link.id));
            if (link.child && link.parent) clearCompleteLists();
          }}>Remove child link</button>
        </fieldset>)}
        {problemNote('children')}
        {children.length >= familyLimits.childLinks && <p class="own-hint" id="own-children-full">{familySizeRefusal}</p>}
        <button type="button" disabled={children.length >= familyLimits.childLinks}
          aria-describedby={!heirs.length ? 'own-children-hint' : children.length >= familyLimits.childLinks ? 'own-children-full' : undefined}
          onClick={() => setChildren([...children, { id: crypto.randomUUID(), child: '', parent: '', eligible: '' }])}>Add a child link</button>
      </fieldset>
      {electionNeeded && <fieldset disabled={busy}>
        <legend>Election</legend>
        <label>Widow's election <select ref={election} name="election" value={electionAnswer}
          onChange={(event) => setElectionChoice({
            answer: event.currentTarget.value as FamilyFileValues['electionAnswer'], widows: widowKey })}>
          <option value="">Unknown</option><option value="child_part">Child's part</option><option value="dower">Dower</option>
          <option value="none">No election of a child's part</option>
        </select></label>
      </fieldset>}
      {!fileError && refusal && <RefusalToast refusal={refusal} heading="Shares stopped" dismiss={() => setRefusal(undefined)}
        onFix={fieldName ? () => focusField(fieldName) : undefined} />}
      {!fileError && submitError && <p role="alert">{submitError}</p>}
      {!fileError && checked && hasProblems && <p class="own-error"><span aria-hidden="true">! </span>Fix the marked fields above.</p>}
      <div class="own-actions">
        <ActionBlock type="submit" disabled={busy || !electionEras || gedcomLoading}>{pending === 'shares' ? 'Working out shares' : 'Work out shares'}</ActionBlock>
        <button type="button" disabled={busy} onClick={cancel}>Back to court family</button>
      </div>
    </form>
    <input ref={gedcomInput} type="file" accept=".ged" aria-label={importGedcomLabel} hidden
      onChange={(event) => openGedcomFile(event.currentTarget)} />
    {gedcom && <gedcom.ui.GedcomReview {...gedcom.result}
      add={(family) => loadFamilyFile(family, gedcom.sample ? undefined : stateLand.primary.state)} close={closeGedcomReview} />}
  </article>;
}

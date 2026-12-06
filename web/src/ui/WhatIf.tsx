import { useRef, useState } from 'preact/hooks';
import type { FamilyExport, Person } from '../engine/export-types';
import type { GraphSize, Refusal, RuleEraChoice, Snapshot, WorkerRequest, WorkerResponse } from '../engine/protocol';
import type { Holding } from '../engine/verify';
import { aliveWithoutDeath } from '../engine/what-if';
import { dateText } from './answer';
import { AsOfRefusal } from './AsOfRefusal';
import { lawYears } from './law-years';
import { RefusalToast } from './RefusalToast';
import { CodeList } from './RefusalCodes';
import { deathNotWorkedOut } from './refusal-text';
import { landPattern, layoutLandBar, orderLandRows, type LandPattern } from './land-layout';
import './what-if.css';

type Facts = FamilyExport['facts'];
type Deaths = FamilyExport['deaths'];
// era: the rule era the death is worked out under instead of its own, with its years for the heading.
export type Asked = { person: string; died: [string, string] | null; era?: { id: string; years: string }; asof: string; deaths: Deaths };
type Change = 'remove' | 'move' | 'era';

// Reasons a record can refuse a death only because of the rule era its dates fall in. Another era
// may answer them: a husband the old law didn't cover, an election it required.
const lawCodes = new Set(['spouse_not_covered', 'election_unknown', 'shares_count_unsettled', 'era_span', 'no_era',
  'unverified_era', 'not_person_checked', 'rule_date_disputed']);
export type Outcome =
  | { asked: Asked; before: Snapshot; after: Snapshot; stopped: Array<{ person: string; codes: string[] }>;
      graph: Record<'before' | 'during' | 'after', GraphSize> }
  | { asked: Asked; refusal: Refusal }
  | { asked: Asked; failed: true };

// Why a law can't answer, in a few words beside its years.
const unusedLaw: Readonly<Record<string, string>> = {
  unverified_era: 'not verified', not_person_checked: 'not checked yet', rule_date_disputed: 'start date disputed',
};

const fraction = (row?: Holding) => row ? `${row.num}/${row.den}` : 'No share';
// A typed date the browser allows but no calendar date matches (a five-digit year) stays as typed.
const longDate = (iso: string) => /^\d{4}-\d{2}-\d{2}$/.test(iso) && !Number.isNaN(Date.parse(iso)) ? dateText(iso) : iso;

// Every owner in either reading, in the order the family's own reading lists them, then any new owner.
function compareRows(before: Holding[], after: Holding[]) {
  const was = new Map(before.map((row) => [row.owner, row]));
  const now = new Map(after.map((row) => [row.owner, row]));
  return [...new Set([...was.keys(), ...now.keys()])].map((owner) => {
    const a = was.get(owner);
    const b = now.get(owner);
    const changed = (a?.num ?? 0n) * (b?.den ?? 1n) !== (b?.num ?? 0n) * (a?.den ?? 1n);
    return { owner, a, b, changed };
  });
}

// The date both readings are compared on: the end of every recorded death range, the moved one
// included, so no death range covers it.
export function compareDate(facts: Facts, died: [string, string] | null) {
  const ends = facts.people.flatMap(({ died_to }) => died_to ? [died_to] : []);
  return [...ends, ...(died ? [died[1]] : [])].sort().at(-1)!;
}

export function WhatIf({ facts, deaths, names, send, privateFamily }: {
  facts: Facts;
  deaths: Deaths;
  names: ReadonlyMap<string, string>;
  send: (request: WorkerRequest) => Promise<WorkerResponse>;
  privateFamily: boolean;
}) {
  const [change, setChange] = useState<Change>('remove');
  const [chosen, setChosen] = useState<string>();
  const [eras, setEras] = useState<RuleEraChoice[]>();
  const [erasFailed, setErasFailed] = useState(false);
  const settled = new Set(deaths.filter(({ settled }) => settled).map(({ person }) => person));
  // A death refused only for its law's reasons can be tried under another law.
  const lawRefused = new Set(deaths.filter(({ settled, codes }) => !settled && codes.length > 0
    && codes.every((code) => lawCodes.has(code))).map(({ person }) => person));
  const choices = facts.people.filter(({ id, died_to }) => died_to && (settled.has(id) || lawRefused.has(id)))
    .sort((a, b) => a.died_to!.localeCompare(b.died_to!));
  const [pending, setPending] = useState(false);
  const [outcome, setOutcome] = useState<Outcome>();
  // Each question asked; a reply to an older one, or to a question the form has moved on from, is dropped.
  const question = useRef(0);
  // The latest death by default: taking it away or moving it leaves every earlier death as the
  // record has it, so the first try answers instead of stopping on an earlier death's survivors.
  const person = choices.find(({ id }) => id === chosen) ?? choices[choices.length - 1];
  // The other laws this death could be worked out under: every era but the one the record used.
  const today = new Date().toISOString().slice(0, 10);
  const recordedEra = deaths.find((death) => death.person === person?.id)?.era;
  // Newest law first; a law the engine would refuse to settle under goes last, labelled with why.
  const laws = (eras ?? []).map((era) => ({ ...era, years: lawYears(era.from, era.to, today) }))
    .filter(({ id }) => id !== recordedEra)
    .sort((a, b) => Number(a.unused !== null) - Number(b.unused !== null) || b.from.localeCompare(a.from));
  // A refused death has no worked-out estate to move or take away: only another law can change it.
  const asking: Change = person && !settled.has(person.id) ? 'era' : change;
  const lawsMissing = asking === 'era' && laws.length === 0;
  // A result belongs to the family and the person it was read for; an edit to the family clears it.
  const shown = outcome?.asked.deaths === deaths && outcome.asked.person === person?.id ? outcome : undefined;
  function moveOn() {
    question.current++;
    setOutcome(undefined);
  }

  // The rule book's eras, read from the worker the first time the panel opens. The worker takes one
  // request at a time, so a busy worker is asked again a few times; until then the panel offers only
  // the date changes, and a death only another law can change says the laws are loading. If they
  // never load, it says so, and opening the panel again asks again. A worker that never answers
  // would leave them loading for good, so after 5 seconds the panel says they did not load, and
  // still takes them if they arrive.
  async function loadEras(attempt = 0) {
    if (eras) return;
    setErasFailed(false);
    const reply = send({ kind: 'rule_eras' });
    const late = new Promise<'late'>((resolve) => setTimeout(() => resolve('late'), 5000));
    try {
      const first = await Promise.race([reply, late]);
      if (first === 'late') {
        setErasFailed(true);
        reply.then((answer) => { if (answer.kind === 'rule_eras') setEras(answer.eras); }, () => undefined);
        return;
      }
      if (first.kind === 'rule_eras') return setEras(first.eras);
    } catch {
      // Asked again below.
    }
    if (attempt < 3) setTimeout(() => void loadEras(attempt + 1), 300);
    else setErasFailed(true);
  }

  async function submit(event: SubmitEvent & { currentTarget: HTMLFormElement }) {
    event.preventDefault();
    if (pending || !person) return;
    const form = new FormData(event.currentTarget);
    const from = String(form.get('date') ?? '');
    const died: [string, string] | null = asking === 'move' ? [from, String(form.get('end') ?? '') || from] : null;
    const law = asking === 'era' ? laws.find(({ id }) => id === String(form.get('era'))) : undefined;
    if (asking === 'era' && !law) return;
    const asked: Asked = { person: person.id, died, asof: compareDate(facts, died), deaths,
      ...(law ? { era: { id: law.id, years: law.years } } : {}) };
    const alive = died || law ? undefined : aliveWithoutDeath(person);
    const ticket = ++question.current;
    setPending(true);
    try {
      const reply = await send(law ? { kind: 'what_if_era', person: person.id, era: law.id, asof: asked.asof, privateFamily }
        : { kind: 'what_if', person: person.id, died, asof: asked.asof, privateFamily, ...(alive ? { alive_on: alive } : {}) });
      if (ticket !== question.current) return;
      if (reply.kind === 'what_if' && reply.person === person.id && reply.after.asof === asked.asof) {
        setOutcome({ asked, before: reply.before, after: reply.after, stopped: reply.stopped, graph: reply.graph });
      } else if (reply.kind === 'refused') {
        setOutcome({ asked, refusal: reply });
      } else {
        setOutcome({ asked, failed: true });
      }
    } catch {
      if (ticket === question.current) setOutcome({ asked, failed: true });
    } finally {
      setPending(false);
    }
  }

  if (!choices.length) return null;
  return <details class="what-if" onToggle={(event) => { if (event.currentTarget.open) void loadEras(); }}>
    <summary>What if a death were different</summary>
    <form class="what-if-form" autoComplete="off" onSubmit={submit}>
      <label>Person <select name="person" value={person.id} onChange={(event) => {
        moveOn();
        setChosen(event.currentTarget.value);
      }}>
        {choices.map(({ id, name, died_to }) => <option key={id} value={id}>{name} ({died_to!.slice(0, 4)})</option>)}
      </select></label>
      <label>Change <select value={asking} onChange={(event) => {
        moveOn();
        setChange(event.currentTarget.value as Change);
      }}>
        {settled.has(person.id) && <>
          <option value="remove">No recorded death</option>
          <option value="move">Died on another date</option>
        </>}
        {(laws.length > 0 || !settled.has(person.id)) && <option value="era">Under another law</option>}
      </select></label>
      {asking === 'era' && laws.length > 0 && <label>Law for deaths <select name="era" onChange={moveOn}>
        {laws.map(({ id, years, unused }) => <option key={id} value={id}>
          {unused ? `${years} (${unusedLaw[unused] ?? "can't answer"})` : years}</option>)}
      </select></label>}
      {/* Mounted for the form's life, so the line is announced when it appears. */}
      <p class={lawsMissing ? 'what-if-note' : 'visually-hidden'} role="status">
        {!lawsMissing ? '' : erasFailed ? 'The laws did not load. Close this panel and open it again.' : 'Loading the laws.'}</p>
      {asking === 'move' && <div class="what-if-dates">
        <label>Date of death <input type="date" name="date" required max="9999-12-31" onInput={moveOn} /></label>
        <label>End of range (optional) <input type="date" name="end" max="9999-12-31" onInput={moveOn} /></label>
      </div>}
      <button class="what-if-try" type="submit" aria-disabled={pending || lawsMissing}>{pending ? 'Working it out' : 'Try it'}</button>
    </form>
    {shown && <WhatIfOutcome outcome={shown} people={facts.people} names={names} privateFamily={privateFamily}
      dismiss={() => setOutcome(undefined)} />}
  </details>;
}

// Each owner's pattern, the same in the before and the what-if strips: the order the family's own
// reading draws them in, then any new owner in the what-if's order.
function ownerPatterns(before: Holding[], after: Holding[]) {
  const patterns = new Map<string, LandPattern>();
  for (const rows of [before, after]) {
    for (const row of orderLandRows(rows)) {
      if (!patterns.has(row.owner)) patterns.set(row.owner, landPattern({ kind: 'owner', row, weight: 0n }, patterns.size));
    }
  }
  return patterns;
}

// One reading as a thin bar, each owner's piece sized by its share. The table below names them.
function ShareStrip({ label, rows, patterns }: { label: string; rows: Holding[]; patterns: ReadonlyMap<string, LandPattern> }) {
  const { segments } = layoutLandBar(orderLandRows(rows), 0);
  const columns = segments.map(({ weight }) => `minmax(0, ${weight}fr)`).join(' ');
  return <div class="what-if-bar">
    <span>{label}</span>
    {/* A ref callback, not an effect, so the strip gets its columns each time it mounts. */}
    <div class="what-if-strip" ref={(element) => { if (element) element.style.gridTemplateColumns = columns; }}>
      {segments.map((segment, index) => <span key={segment.kind === 'owner' ? segment.row.owner : segment.kind} data-segment={segment.kind}
        data-strip-owner={segment.kind === 'owner' ? segment.row.owner : undefined}
        data-pattern={segment.kind === 'owner' ? patterns.get(segment.row.owner) : landPattern(segment, index)} />)}
    </div>
  </div>;
}

// The asked question as a heading at the result's level.
function askedHeading(level: 2 | 3, heading: string) {
  return level === 2 ? <h2 class="what-if-asked" tabIndex={-1}>{heading}</h2> : <h3 class="what-if-asked">{heading}</h3>;
}

export function WhatIfOutcome({ outcome, people, names, dismiss, privateFamily, level = 3 }: {
  outcome: Outcome;
  people: Person[];
  names: ReadonlyMap<string, string>;
  dismiss: () => void;
  privateFamily: boolean;
  // The result's heading level: 3 inside the what-if form, 2 under the land bar.
  level?: 2 | 3;
}) {
  const { asked } = outcome;
  const name = names.get(asked.person) ?? asked.person;
  const [from, to] = asked.died ?? [];
  const heading = asked.era ? `If the law for deaths ${asked.era.years.replace(/^Before/, 'before')} applied to ${name}`
    : !asked.died ? `If ${name} had no recorded death`
    : from === to ? `If ${name} died on ${longDate(from!)}` : `If ${name} died between ${longDate(from!)} and ${longDate(to!)}`;
  if ('failed' in outcome) return <p class="what-if-result" role="alert" tabIndex={-1}>The what-if did not run.</p>;
  if ('refusal' in outcome) {
    return <div class="what-if-result">
      {askedHeading(level, heading)}
      <RefusalToast refusal={outcome.refusal} heading="What if stopped" dismiss={dismiss}
        name={outcome.refusal.detail.death ? names.get(outcome.refusal.detail.death) ?? outcome.refusal.detail.death : undefined} />
    </div>;
  }
  const { before, after, stopped, graph } = outcome;
  // A date a death range covers has no shares to compare: show the land's own refusal, with the
  // moved death's range where it is the one.
  const unclear = after.unclear.length ? after : before.unclear.length ? before : undefined;
  if (unclear) {
    const dated = new Map(people.map((person) => [person.id, unclear === after && person.id === asked.person
      ? { ...person, died_from: from ?? null, died_to: to ?? null } : person]));
    return <div class="what-if-result">
      {askedHeading(level, heading)}
      <AsOfRefusal snapshot={unclear} people={dated} />
    </div>;
  }
  const rows = compareRows(before.rows, after.rows);
  const patterns = ownerPatterns(before.rows, after.rows);
  const changed = rows.filter((row) => row.changed).length;
  // An owner who died with an estate this family's record does not work out, as on the land bar.
  // The summary counts the what-if's open estates; each share cell marks its own.
  const open = rows.filter(({ b }) => b?.died_unsettled);
  const unsettled = open.length;
  // Why each is open: the codes the what-if's replay stopped on, or, for a death the court record
  // never listed (no codes), that the record does not work it out.
  const reasons = open.flatMap(({ owner }) => {
    const name = names.get(owner) ?? owner;
    const codes = stopped.find(({ person }) => person === owner)?.codes ?? [];
    return codes.length ? [...new Set(codes)].map((code) => ({ key: `${owner}/${code}`, text: deathNotWorkedOut(name, code, privateFamily) }))
      : [{ key: owner, text: privateFamily ? `${name}'s estate is not worked out.`
        : `The court record does not work out ${name}'s estate.` }];
  });
  const openCodes = open.flatMap(({ owner }) => stopped.find(({ person }) => person === owner)?.codes ?? []);
  // The worked-out estate's steps, with the statute line and source each one cites.
  const seen = new Set<string>();
  const steps = after.paths.flatMap(({ lines }) => lines.flatMap(({ steps }) => steps))
    .filter((step) => step.from === asked.person && !seen.has(step.to) && seen.add(step.to));
  return <section class="what-if-result" aria-label="What-if result">
    <div class="what-if-heading">
      {level === 2 ? <h2 tabIndex={-1}>{heading}</h2> : <h3>{heading}</h3>}
      <button type="button" aria-label="Hide what-if result" onClick={dismiss}>Hide</button>
    </div>
    <p class="what-if-count" role="status">{changed === 0 ? `${asked.era ? 'Same shares under this law' : 'No share changes'} on ${dateText(asked.asof)}.`
      : `${changed} ${changed === 1 ? 'owner changes' : 'owners change'} on ${dateText(asked.asof)}.`}
      {unsettled > 0 && ` ${unsettled === 1 ? '1 estate is' : `${unsettled} estates are`} not worked out in the what-if.`}</p>
    {/* The two readings as bars, for the eye; the table below holds the same shares in words. */}
    <div class="what-if-bars" aria-hidden="true">
      <ShareStrip label="Before" rows={before.rows} patterns={patterns} />
      <ShareStrip label="What if" rows={after.rows} patterns={patterns} />
    </div>
    <table>
      <caption class="visually-hidden">Shares before and in the what-if</caption>
      <thead><tr><th scope="col">Owner</th><th scope="col">Before</th><th scope="col">What if</th></tr></thead>
      <tbody>{rows.map(({ owner, a, b, changed }, index) => <tr key={owner} data-what-if-owner={owner} data-changed={changed || undefined}
        style={`--row: ${index}`}>
        <th scope="row"><span class="land-swatch" data-pattern={patterns.get(owner)} aria-hidden="true" />{names.get(owner) ?? owner}
          {changed && <> <span class="what-if-tag">Changed</span></>}</th>
        {[a, b].map((row, index) => <td key={index}>{fraction(row)}
          {row?.died_unsettled && <> <span class="what-if-tag">Estate not worked out</span></>}</td>)}
      </tr>)}</tbody>
    </table>
    {reasons.length > 0 && <ul class="what-if-open" role="list" aria-label="Why estates are not worked out">
      {reasons.map(({ key, text }) => <li key={key} data-what-if-open={key}>{text}</li>)}</ul>}
    <p class="what-if-note">Tried on a copy. The family's land is unchanged.</p>
    <details class="what-if-details">
      <summary>Details</summary>
      {steps.length > 0 && <>
        <p>{name}'s estate, worked out under {steps[0].era.title}:</p>
        <ul>{steps.map(({ to, share, statute }) => <li key={to} data-what-if-step={to}>
          {names.get(to) ?? to} <strong>{share.num}/{share.den}</strong>. {statute.cite}.{' '}
          <a href={statute.url} target="_blank" rel="noreferrer">Source</a>
        </li>)}</ul>
      </>}
      <p data-what-if-graph>Copy, with the rule book loaded: {graph.during.nodes} nodes, {graph.during.relationships} relationships.
        Family graph before: {graph.before.nodes} nodes, {graph.before.relationships} relationships.
        After: {graph.after.nodes} nodes, {graph.after.relationships} relationships.</p>
      {openCodes.length > 0 && <CodeList codes={openCodes} />}
    </details>
  </section>;
}

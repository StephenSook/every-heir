import { createPortal } from 'preact/compat';
import { useEffect, useLayoutEffect, useRef, useState } from 'preact/hooks';
import { stateNames, type State } from '../engine/state-names';
import type { StateFamily, StateTract, StateWorksheet } from '../engine/state-worksheet';
import type { WorkerRequest, WorkerResponse } from '../engine/protocol';
import { dateText } from './answer';
import { CommandMenu } from './CommandMenu';
import { courtFamilies, verdictWord } from './court-families';
import { coveredStateGroups, startStateHref } from './covered-states';
import { refusalCopy } from './refusal-text';
import { goTo, pageTitle } from './router';
import type { StateMap as StateMapView } from './StateMap';
import './state-land.css';

const usualSharesQuestion = 'Check the estate record for rights that could change the shares. Answer the question about the usual land shares on the family form.';
const stateReasons: Record<string, string> = {
  fl_homestead: 'Florida has separate rules for a homestead. Ask a Florida probate lawyer.',
  fl_homestead_unknown: "Record whether this tract was the person's homestead at death.",
  fl_descendants_unconfirmed: 'Check which children and later generations each spouse has.',
  ny_estate_value_required: "New York uses the value of the estate to find the spouse's share. Ask a New York probate lawyer.",
  state_descendants_incomplete: 'Check that the list includes all their children, grandchildren and later generations.',
  state_era_unavailable: 'The state rules here do not cover those death dates.',
  state_heir_class_unmodeled: 'The state rules here do not cover these heirs.',
  state_survivorship_unconfirmed: 'The dates do not show whether a person lived long enough to inherit.',
  state_special_rights_unresolved: usualSharesQuestion,
  sc_ordinary_shares_unconfirmed: usualSharesQuestion,
  tx_ordinary_shares_unconfirmed: usualSharesQuestion,
  va_ordinary_shares_unconfirmed: usualSharesQuestion,
  al_ordinary_shares_unconfirmed: usualSharesQuestion,
  al_parents_unconfirmed: 'Add each parent who could inherit. Enter their dates and link them in Children. Answer the question about the parents on the family form.',
  birth_unclear: 'Check the birth date for each child who could receive a share.',
  as_of_unclear: 'Choose a date before the first possible day of death or on or after the last day.',
};

// After a Menu action leaves this land, the court land's heading takes focus. The Menu hands focus to
// its trigger, which goes away with this land, and a court family's land is the same view as this page,
// so the router won't move focus (Reed's land is already mounted behind the worked example). Wait,
// a frame at a time, until this land has gone, then focus the land's heading unless focus moved on.
function focusLandAfterLeaving() {
  let frames = 0;
  const tick = () => {
    if (document.querySelector('.state-land:not([hidden])') && frames++ < 30) {
      requestAnimationFrame(tick);
      return;
    }
    const active = document.activeElement;
    if (active && active !== document.body && !document.querySelector('#command-menu')?.contains(active)) return;
    document.querySelector<HTMLElement>('#land h1')?.focus({ preventScroll: true });
  };
  requestAnimationFrame(tick);
}

function StopReasons({ codes, state }: { codes: string[]; state: State }) {
  return <ul class="state-owners">{codes.map((code, index) => <li key={`${code}-${index}`}>
    <p>{state === 'AL' && code === 'state_survivorship_unconfirmed'
      ? 'Check the dates for each surviving heir. Answer the question about living at least five days after the death on the family form.'
      : stateReasons[code] ?? refusalCopy(code)?.reason ?? 'The record does not give enough facts to show shares.'}</p>
    <code>{code}</code>
  </li>)}</ul>;
}

function TractShares({ tract, names }: { tract: StateTract; names: ReadonlyMap<string, string> }) {
  // aria-label, not aria-labelledby: as with Ask the graph, the axe check crashed Playwright's
  // Firefox on the labelled version (a test-tool crash, not one users meet).
  return <section class="state-tract" aria-label={tract.name}>
    <p class="state-name">{stateNames[tract.state]}</p>
    <h2>{tract.name}</h2>
    {tract.state === 'GA' ? <p><a href="#/check">Georgia engine court checks</a></p>
      // New York has a smaller sealed check of four opinions (state-courts/), shown in the repo only.
      : <p>{tract.state === 'NY' ? 'Statute-checked. A smaller court check of four New York opinions is in the repo.'
        : 'Statute-checked. No court cases yet.'}</p>}
    {'codes' in tract ? <>
      <h3>Shares stopped</h3>
      {tract.entry ? <p>{tract.about ? `A fact about ${tract.about}` : 'A fact for this state'} could not be entered.</p>
        : tract.about && <p>At {tract.about}'s death.</p>}
      <StopReasons codes={tract.codes} state={tract.state} />
    </> : <>{!tract.owners.length ? <p>No recorded owners.</p> :
      <ul class="state-owners">{tract.owners.map(({ owner, num, den }) => {
        const steps = tract.paths.find((path) => path.owner === owner)?.lines.flatMap(({ steps }) => steps) ?? [];
        return <li key={owner}>
          <h3>{names.get(owner) ?? owner} <strong>{num.toString()}/{den.toString()}</strong></h3>
          {steps.length ? [...new Map(steps.map(({ statute }) => [statute.key, statute])).values()].map((statute) =>
            <div class="state-source" key={statute.key}>
              <a href={statute.url} target="_blank" rel="noreferrer">{statute.cite}</a>
              <blockquote cite={statute.url}>{statute.reading_text}</blockquote>
            </div>) : <p>Original holding.</p>}
        </li>;
      })}</ul>}
      {tract.methodQuotes && <>
        <h3>How the shares divide</h3>
        {tract.methodQuotes.map(({ key, cite, url, text }) => <div class="state-source" key={key}>
          <a href={url} target="_blank" rel="noreferrer">{cite}</a>
          <blockquote cite={url}>{text}</blockquote>
        </div>)}
      </>}
      {tract.later && <>
        <h3>A later death is not worked out</h3>
        {tract.later.about && <p>At {tract.later.about}'s death.</p>}
        <StopReasons codes={tract.later.codes} state={tract.state} />
      </>}
    </>}
  </section>;
}

export function StateLand({ initial, family, send, openCourt, changeFamily, hidden, view, worked }: {
  initial: StateWorksheet; family: StateFamily;
  send: (request: WorkerRequest) => Promise<WorkerResponse>;
  // For the worked example, the reason each state gives its shares.
  openCourt: () => void; changeFamily?: () => void; hidden: boolean; view: string; worked?: string;
}) {
  const [worksheet, setWorksheet] = useState(initial);
  const [asof, setAsOf] = useState(initial.asof);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const heading = useRef<HTMLHeadingElement>(null);
  const title = worked ? 'Georgia and Florida worked example' : 'Your land shares';
  const names = new Map(worksheet.people.map(({ id, name }) => [id, name]));
  // The worked example's map, with its styles and shapes, loads on demand, outside the offline
  // precache. A typed family's land never loads it, so it makes no requests.
  const [StateMap, setStateMap] = useState<typeof StateMapView>();
  useEffect(() => {
    if (!worked) return;
    let active = true;
    import('./StateMap').then(({ StateMap: map }) => { if (active) setStateMap(() => map); }, () => {
      // Offline or blocked: the land shows without a map.
    });
    return () => { active = false; };
  }, [worked]);

  useLayoutEffect(() => {
    if (hidden) return;
    document.title = pageTitle(view, title);
    window.scrollTo(0, 0);
    heading.current?.focus({ preventScroll: true });
  }, [hidden, view, title]);

  async function readDate() {
    setBusy(true);
    setError('');
    try {
      const reply = await send({ kind: 'state_worksheet', family, asof });
      if (reply.kind === 'state_worksheet') setWorksheet(reply.worksheet);
      else setError(reply.kind === 'state_read_refused' && reply.messages[0]
        ? reply.messages[0] : 'The shares could not be read for that date.');
    } catch {
      setError('The shares could not be read for that date.');
    } finally {
      setBusy(false);
    }
  }

  // The header links hide on a phone, so this land offers the Menu as every other view does. The
  // worked example lists the court families; a typed family lists only itself, as its own land does.
  const menu = !hidden && createPortal(<CommandMenu
    families={worked
      ? courtFamilies.map(({ title: label, href, verdict }) => ({ label, arrow: true, detail: verdictWord(verdict), run: () => { goTo(href); focusLandAfterLeaving(); } }))
      : [{ label: title, current: true, run: () => heading.current?.focus() }]}
    actions={[
      { label: 'Back to court family', arrow: true, run: () => { openCourt(); focusLandAfterLeaving(); } },
      ...(changeFamily ? [{ label: 'Change this family', arrow: true, run: changeFamily }] : []),
      { label: 'Court check', arrow: true, run: () => goTo('#/check') },
      { label: 'For judges', arrow: true, run: () => goTo('#/judge') },
    ]} />, document.querySelector('#command-menu')!);

  return <>{menu}<article class="state-land worksheet own-family" hidden={hidden}>
    <h1 ref={heading} tabIndex={-1}>{title}</h1>
    {worked && <><p>This worked example uses a family made for the calculation. It has no court case.</p>
      <p>{worked}</p></>}
    <p>Land follows the law of its state. Not legal advice.</p>
    <form class="record-action" onSubmit={(event) => { event.preventDefault(); if (asof && !busy) void readDate(); }}>
      <div class="own-actions state-date">
        <label>Date to check <input type="date" value={asof} required disabled={busy}
          min="0001-01-01" max="9999-12-31" onInput={(event) => setAsOf(event.currentTarget.value)} /></label>
        <button type="submit" disabled={busy || !asof}>Check date</button>
      </div>
    </form>
    {error && <p role="alert">{error}</p>}
    <p class="state-as-of" aria-live="polite">Shares on {dateText(worksheet.asof)}</p>
    <div class="state-tracts">
      {worksheet.tracts.map((tract) => <TractShares tract={tract} names={names} key={tract.id} />)}
    </div>
    {/* The covered states, each a link to the family form with its land chosen. The list is here,
        so it shows offline; only the map drawn above it loads on demand. */}
    {worked && <section class="state-map" data-state-map>
      <h2>States covered</h2>
      <p>Choose a state to start a family there.</p>
      {StateMap && <StateMap />}
      <div class="state-map-key">
        {coveredStateGroups().map(({ label, court, states }) => <div key={label}>
          <h3><span class={`state-map-swatch${court ? ' court' : ''}`} aria-hidden="true" />{label}</h3>
          <ul>{states.map((state) => <li key={state}>
            <a class="text-target" href={startStateHref(state)} aria-label={`Start a family in ${stateNames[state]}`}>{stateNames[state]}</a>
          </li>)}</ul>
        </div>)}
      </div>
    </section>}
    <div class="own-actions record-action state-back">
      {changeFamily && <button type="button" onClick={changeFamily}>Change this family</button>}
      <button type="button" onClick={openCourt}>Back to court family</button>
    </div>
  </article></>;
}

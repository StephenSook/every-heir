import { createContext } from 'preact';
import { useContext, useEffect, useId, useRef, useState } from 'preact/hooks';
import type { Person } from '../engine/export-types';
import { originalHoldingsDate, type Snapshot } from '../engine/protocol';
import type { Holding } from '../engine/verify';
import { dateText } from './answer';
import { restoreFocusLater } from './focus';
import { orderLandRows } from './land-layout';

export const signatureLimit = 'Owners under the facts entered here. A lawyer confirms who must sign.';
// The worksheet link keeps the family that is on the land.
export const WorksheetHref = createContext('#/worksheet');

export function ownerStatus(row: Holding, person: Person | undefined, snapshot: Snapshot) {
  if (row.died_unsettled) return { status: 'Estate unsettled', missing: 'Confirm the estate record and heirs.' };
  // Living on record: known alive on the date or later, and, when a birth range is recorded,
  // born by the date at the latest. An owner who may have been born after it is not on record,
  // unless the record has them alive on the date itself.
  const bornBy = !person?.born_to || person.born_to <= snapshot.asof || person.alive_on === snapshot.asof;
  if (snapshot.asof !== originalHoldingsDate && person?.alive_on && person.alive_on >= snapshot.asof && bornBy) {
    return { status: 'Living on record', missing: '' };
  }
  return { status: 'Living status unknown', missing: 'Confirm whether the owner is living. If deceased, find the death and estate records.' };
}

export function SignatureList({ snapshot, people, beforeDeaths = false }: {
  snapshot: Snapshot;
  people: ReadonlyMap<string, Person>;
  // The replay's first step: the first holding, before any recorded death.
  beforeDeaths?: boolean;
}) {
  const worksheetHref = useContext(WorksheetHref);
  const [phone, setPhone] = useState(() => matchMedia('(max-width: 899px)').matches);
  const dialog = useRef<HTMLDialogElement>(null);
  const opener = useRef<HTMLButtonElement>(null);
  const close = useRef<HTMLButtonElement>(null);
  const headingId = useId();
  useEffect(() => {
    const media = matchMedia('(max-width: 899px)');
    function resized() {
      dialog.current?.close();
      setPhone(media.matches);
    }
    media.addEventListener('change', resized);
    return () => media.removeEventListener('change', resized);
  }, []);

  function dismiss() {
    dialog.current?.close();
    restoreFocusLater(() => opener.current, () => dialog.current);
  }

  const unclear = snapshot.unclear.length > 0;
  const rows = unclear ? [] : orderLandRows(snapshot.rows);
  // The label keeps its own element, so "Whose signature" stays a fixed phrase beside the count.
  // While shares are not known, there is no count: "(0)" would read as nobody needing to sign.
  const heading = unclear ? <span>Whose signature</span> : <><span>Whose signature</span> ({rows.length})</>;
  const content = <>
    {rows.length ? <table class="record-table signature-table">
      <caption>{beforeDeaths || snapshot.asof === originalHoldingsDate ? 'Original owners' : `Owners on ${dateText(snapshot.asof)}`}</caption>
      <thead><tr><th scope="col">Owner</th><th scope="col">Share</th><th scope="col">Status</th></tr></thead>
      <tbody>{rows.map((row) => {
        const { status, missing } = ownerStatus(row, people.get(row.owner), snapshot);
        return <tr key={`${row.tract}/${row.owner}`}><th scope="row">{people.get(row.owner)?.name ?? row.owner}</th>
          <td>{row.num}/{row.den}</td><td>{status}{missing && <small>{missing}</small>}</td></tr>;
      })}</tbody>
    </table> : <p>{unclear ? 'Not known on this date.' : 'No recorded owners.'}</p>}
    <a class="record-action" href={worksheetHref}>Print worksheet</a>
    {!unclear && <p class="record-limit">{signatureLimit}</p>}
  </>;
  if (phone) return <>
    <button type="button" ref={opener} class="signature-opener" aria-haspopup="dialog" onClick={() => {
      dialog.current?.showModal();
      close.current?.focus();
    }}>{heading}</button>
    <dialog class="edit-sheet signatures" ref={dialog} aria-labelledby={headingId}
      onCancel={(event) => { event.preventDefault(); dismiss(); }}>
      <header class="edit-sheet-header">
        <h2 id={headingId} class="panel-heading">{heading}</h2>
        <button type="button" aria-label="Close signatures" ref={close} onClick={dismiss}>Close</button>
      </header>
      {content}
    </dialog>
  </>;
  return <details class="record-disclosure signatures">
    <summary><h2>{heading}</h2></summary>
    {content}
  </details>;
}

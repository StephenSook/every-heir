import { useEffect, useRef, useState } from 'preact/hooks';
import type { Person } from '../engine/export-types';
import type { Snapshot } from '../engine/protocol';
import type { Holding } from '../engine/verify';

export const signatureLimit = 'Owners under the facts entered here. A lawyer confirms who must sign.';

export function ownerStatus(row: Holding, person: Person | undefined, snapshot: Snapshot) {
  if (row.died_unsettled) return { status: 'Estate unsettled', missing: 'Confirm the estate record and heirs.' };
  if (snapshot.unclear.includes(row.owner)) return { status: 'Death date uncertain', missing: 'Confirm the death date.' };
  if (person?.alive_on && person.alive_on >= snapshot.asof) return { status: 'Living on record', missing: '' };
  return { status: 'Status today unknown', missing: 'Confirm whether the owner is living. If deceased, find the death and estate records.' };
}

export function SignatureList({ snapshot, people, load, failed }: {
  snapshot?: Snapshot;
  people: ReadonlyMap<string, Person>;
  load: (open: boolean) => void;
  failed: boolean;
}) {
  const [phone, setPhone] = useState(() => matchMedia('(max-width: 899px)').matches);
  const dialog = useRef<HTMLDialogElement>(null);
  const opener = useRef<HTMLButtonElement>(null);
  const close = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    const media = matchMedia('(max-width: 899px)');
    function resized() {
      dialog.current?.close();
      load(false);
      setPhone(media.matches);
    }
    media.addEventListener('change', resized);
    return () => media.removeEventListener('change', resized);
  }, [load]);

  function dismiss() {
    dialog.current?.close();
    load(false);
    requestAnimationFrame(() => opener.current?.focus({ preventScroll: true }));
  }

  const content = <>
    {snapshot ? <>
      {snapshot.rows.length ? <table class="record-table signature-table">
        <caption>Today's owners</caption>
        <thead><tr><th scope="col">Owner</th><th scope="col">Share</th><th scope="col">Status</th></tr></thead>
        <tbody>{snapshot.rows.map((row) => {
          const { status } = ownerStatus(row, people.get(row.owner), snapshot);
          return <tr key={`${row.tract}/${row.owner}`}><th scope="row">{people.get(row.owner)?.name ?? row.owner}</th>
            <td>{row.num}/{row.den}</td><td>{status}</td></tr>;
        })}</tbody>
      </table> : <p>No recorded owners.</p>}
      <p><strong>Facts still missing.</strong> Confirm who holds each share today.</p>
      <a class="record-action" href="#/worksheet?date=today">Print worksheet</a>
    </> : <p>{failed ? 'The shares could not be read.' : 'Reading shares'}</p>}
    <p class="record-limit">{signatureLimit}</p>
  </>;
  if (phone) return <>
    <button type="button" ref={opener} class="signature-opener" aria-haspopup="dialog" onClick={() => {
      dialog.current?.showModal();
      close.current?.focus();
      load(true);
    }}>Whose signature</button>
    <dialog class="edit-sheet signatures" ref={dialog} aria-label="Whose signature"
      onCancel={(event) => { event.preventDefault(); dismiss(); }}>
      <header class="edit-sheet-header">
        <h2 class="panel-heading">Signatures</h2>
        <button type="button" aria-label="Close signatures" ref={close} onClick={dismiss}>Close</button>
      </header>
      {content}
    </dialog>
  </>;
  return <details class="record-disclosure signatures" onToggle={(event) => load(event.currentTarget.open)}>
    <summary>Whose signature</summary>
    {content}
  </details>;
}

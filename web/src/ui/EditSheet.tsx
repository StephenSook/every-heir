import type { ComponentChildren } from 'preact';
import { useId, useLayoutEffect, useRef, useState } from 'preact/hooks';
import { childEligibility } from '../engine/child-eligibility';
import type { EditChange } from '../engine/edit-facts';
import type { Person } from '../engine/export-types';
import { BreakItPresets } from './BreakItPresets';
import { privateText } from './PrivacyNotice';

const tabs = ['Add a person', 'Change a date', 'Try to break it'];
type DateKind = 'died' | 'born' | 'alive_on';

function formValue(form: FormData, field: string) {
  return String(form.get(field) ?? '').trim();
}

export function EditSheet({ people, busy, apply, close, cancel, feedback, hasFeedback, reedExamples }: {
  people: Person[];
  busy: boolean;
  apply: (changes: EditChange[]) => void;
  close: () => void;
  cancel: () => void;
  feedback: ComponentChildren;
  hasFeedback: boolean;
  reedExamples: boolean;
}) {
  const id = useId();
  const dialog = useRef<HTMLDialogElement>(null);
  const closeButton = useRef<HTMLButtonElement>(null);
  const [tab, setTab] = useState(0);
  const [dateKind, setDateKind] = useState<DateKind>('died');
  // The new person's name and chosen parent, for the eligibility question a parent link needs.
  const [childName, setChildName] = useState('');
  const [parentId, setParentId] = useState('');
  const optionsTabs = reedExamples ? tabs : tabs.slice(0, 2);
  useLayoutEffect(() => {
    const panel = dialog.current!;
    panel.showModal();
    closeButton.current?.focus();
    return () => panel.close();
  }, []);
  const options = people.map((person, index) => {
    const matches = people.filter(({ name }) => name === person.name);
    const ordinal = people.slice(0, index + 1).filter(({ name }) => name === person.name).length;
    return <option key={person.id} value={person.id}>{person.name}{matches.length > 1 && ` (${ordinal})`}</option>;
  });

  function submit(event: SubmitEvent & { currentTarget: HTMLFormElement }) {
    event.preventDefault();
    if (busy) return;
    const form = new FormData(event.currentTarget);
    if (tab === 0) {
      const name = formValue(form, 'name');
      if (!name) {
        event.currentTarget.querySelector('input')?.focus();
        return;
      }
      const id = crypto.randomUUID();
      const birth = formValue(form, 'birth');
      const parent = formValue(form, 'parent');
      const changes: EditChange[] = [{ kind: 'add_person', id, name,
        born: birth ? [birth, birth] : null, alive_on: formValue(form, 'alive') || null }];
      if (parent) {
        const eligible = formValue(form, 'eligible');
        changes.push({ kind: 'add_child', child: id, parent, eligible: eligible === 'yes' || eligible === 'no' ? eligible : '' });
      }
      apply(changes);
      return;
    }
    const day = formValue(form, 'date');
    const end = formValue(form, 'end') || day;
    const details: Pick<Extract<EditChange, { kind: 'move_dates' }>, DateKind> = dateKind === 'alive_on'
      ? { alive_on: day } : { [dateKind]: [day, end] };
    apply([{ kind: 'move_dates', id: formValue(form, 'person'), ...details }]);
  }

  return <dialog ref={dialog} class="edit-sheet" aria-label="Edit family"
    onCancel={(event) => { event.preventDefault(); cancel(); }}
    onKeyDown={(event) => {
      if (event.key !== 'Tab') return;
      const controls = [...event.currentTarget.querySelectorAll<HTMLElement>(
        'button:not([disabled]), input:not([disabled]), select:not([disabled]), summary',
      )].filter((element) => element.tabIndex >= 0 && element.getClientRects().length > 0);
      const first = controls[0];
      const last = controls.at(-1);
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last?.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first?.focus();
      }
    }}>
    <header class="edit-sheet-header">
      <h2 class="panel-heading">Edit family</h2>
      <button type="button" aria-label="Close edit" ref={closeButton} onClick={close}>Close</button>
    </header>
    <p class="edit-scope">Edits stay in this tab.</p>
    <div class="edit-tabs" role="tablist" aria-label="Edit options">
      {optionsTabs.map((label, index) => <button type="button" role="tab" key={label} id={`${id}-tab-${index}`}
        aria-selected={tab === index} aria-controls={`${id}-panel-${index}`} tabIndex={tab === index ? 0 : -1}
        onClick={() => setTab(index)} onKeyDown={(event) => {
          const step = event.key === 'ArrowRight' ? 1 : event.key === 'ArrowLeft' ? -1 : 0;
          if (!step && event.key !== 'Home' && event.key !== 'End') return;
          event.preventDefault();
          const next = event.key === 'Home' ? 0 : event.key === 'End' ? optionsTabs.length - 1
            : (index + step + optionsTabs.length) % optionsTabs.length;
          setTab(next);
          const target = document.getElementById(`${id}-tab-${next}`);
          target?.focus();
        }}>{label}</button>)}
    </div>
    <div key={tab} id={`${id}-panel-${tab}`} role="tabpanel" aria-labelledby={`${id}-tab-${tab}`}>
      {tab === 2 ? <BreakItPresets busy={busy} apply={apply} />
        : <form class="edit-form" autoComplete="off" onSubmit={submit}
          aria-describedby={hasFeedback ? `${id}-feedback` : undefined}>
          {tab === 0 ? <>
            <label>Name or role <input name="name" required maxLength={100} {...privateText}
              onInput={(event) => setChildName(event.currentTarget.value.trim())} /></label>
            <label><span id={`${id}-parent-label`}>Parent</span>
              <select name="parent" aria-labelledby={`${id}-parent-label`}
                onChange={(event) => setParentId(event.currentTarget.value)}>
                <option value="">No parent selected</option>{options}
              </select>
            </label>
            {parentId && <label>{childEligibility.question(
              childName || 'this person', people.find(({ id }) => id === parentId)?.name ?? 'this parent',
            )}<select name="eligible" defaultValue="">
                <option value="">Choose yes or no</option><option value="yes">Yes</option><option value="no">No</option>
              </select></label>}
            <label>Birth date <input type="date" name="birth" /></label>
            <label>Last known alive <input type="date" name="alive" /></label>
          </> : <>
            <label><span id={`${id}-person-label`}>Person</span>
              <select name="person" aria-labelledby={`${id}-person-label`}>{options}</select>
            </label>
            <label><span id={`${id}-date-kind-label`}>Date to change</span>
              <select value={dateKind} aria-labelledby={`${id}-date-kind-label`}
              onChange={(event) => setDateKind(event.currentTarget.value as DateKind)}>
              <option value="died">Death</option><option value="born">Birth</option>
              <option value="alive_on">Last known alive</option>
            </select></label>
            <label>Date <input type="date" name="date" required /></label>
            {dateKind !== 'alive_on' && <label>End of range (optional) <input type="date" name="end" /></label>}
          </>}
          <button class="edit-primary" type="submit" aria-disabled={busy}>{busy ? 'Replaying' : 'Save and replay'}</button>
        </form>}
    </div>
    <div id={`${id}-feedback`}>{feedback}</div>
  </dialog>;
}

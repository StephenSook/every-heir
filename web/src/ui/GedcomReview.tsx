import { useId, useLayoutEffect, useRef, useState } from 'preact/hooks';
import { completeGedcomFamily, refusalText, type GedcomAnswers, type GedcomDraft, type GedcomQuestion } from '../gedcom/parse';
import { familyFieldLimits, type FamilyFileValues } from './family-file';
import { privateText } from './PrivacyNotice';

const count = (n: number, one: string, many = one + 's') => `${n} ${n === 1 ? one : many}`;

export function GedcomReview({ draft, questions, missing, notes, add, close }: {
  draft: GedcomDraft;
  questions: GedcomQuestion[];
  // What the file did not say, each with where it is asked, and what the import left out.
  missing: string[];
  notes: string[];
  // Opens the family in the form, or says in words why it can't (family-limits.ts).
  add: (family: FamilyFileValues) => string | undefined;
  close: () => void;
}) {
  const titleId = useId();
  const dialog = useRef<HTMLDialogElement>(null);
  const heading = useRef<HTMLHeadingElement>(null);
  const [error, setError] = useState('');

  useLayoutEffect(() => {
    const panel = dialog.current!;
    panel.showModal();
    heading.current?.focus();
    return () => { if (panel.open) panel.close(); };
  }, []);

  function dismiss() {
    dialog.current?.close();
    close();
  }

  function submit(event: SubmitEvent & { currentTarget: HTMLFormElement }) {
    event.preventDefault();
    const fields = new FormData(event.currentTarget);
    const answers: GedcomAnswers = {
      first_holder: String(fields.get('first_holder') ?? ''),
      land_name: String(fields.get('land_name') ?? ''),
      starting_share: String(fields.get('starting_share') ?? ''),
      known_alive: Object.fromEntries(draft.knownAlivePersonIds.map((id) => [id, String(fields.get(id) ?? '')])),
    };
    const result = completeGedcomFamily(draft, answers);
    if ('refused' in result) {
      setError(refusalText(result.refused[0]));
      return;
    }
    const problem = add(result.family);
    if (problem) {
      setError(problem);
      return;
    }
    dismiss();
  }

  // The parser gives the date questions and their record IDs in the same order.
  let knownAliveIndex = 0;
  return <dialog class="gedcom-review" ref={dialog} aria-labelledby={titleId} onCancel={(event) => {
    event.preventDefault();
    dismiss();
  }}>
    <h2 id={titleId} ref={heading} tabIndex={-1}>Review GEDCOM draft</h2>
    <p>{`This file has ${count(draft.people.length, 'person', 'people')}, ${count(draft.marriages.length, 'marriage')}, `
      + `${count(draft.children.length, 'child link')} and ${count(draft.people.filter(({ died }) => died).length, 'death')}.`}</p>
    <h3>What the file did not say</h3>
    <ul class="gedcom-missing">{missing.map((line) => <li key={line}>{line}</li>)}</ul>
    <div class="own-fields gedcom-records">
      <div>
        <h3>People</h3>
        <ul>{draft.people.map(({ id, name }) => <li key={id}>{name}</li>)}</ul>
      </div>
      <div>
        <h3>Marriages</h3>
        {draft.marriages.length ? <ul>{draft.marriages.map(({ left, right }) =>
          <li key={`${left.id} ${right.id}`}>{left.name} and {right.name}</li>)}</ul> : <p>None in this file.</p>}
        <h3>Children</h3>
        {draft.children.length ? <ul>{draft.children.map(({ child, parent }) =>
          <li key={`${child.id} ${parent.id}`}>{child.name} is a child of {parent.name}</li>)}</ul> : <p>None in this file.</p>}
      </div>
    </div>
    {notes.length > 0 && <details>
      <summary>What was left out</summary>
      <ul>{notes.map((note) => <li key={note}>{note}</li>)}</ul>
    </details>}
    <form autoComplete="off" onInput={() => setError('')} onSubmit={submit}>
      <fieldset>
        <legend>Land and first holder</legend>
        <div class="own-fields">
          {questions.map((question) => {
            const { kind, prompt } = question;
            switch (kind) {
              case 'first_holder':
                return <label key={kind}>{prompt}<select name={kind} required>
                  <option value="">{question.candidates.length ? 'Choose a person' : 'No eligible first holder found'}</option>
                  {question.candidates.map(({ name, died }, index) => {
                    const id = draft.holderCandidateIds[index];
                    return <option key={id} value={id}>{name} (died {died})</option>;
                  })}
                </select></label>;
              case 'land_name':
              case 'starting_share':
                return <label key={kind}>{prompt}<input name={kind} required {...privateText}
                  maxLength={kind === 'land_name' ? familyFieldLimits.name : familyFieldLimits.share} /></label>;
              case 'known_alive': {
                const id = draft.knownAlivePersonIds[knownAliveIndex++];
                return <label key={id}>{prompt}<input name={id} type="date" required
                  min="0001-01-01" max="9999-12-31" /></label>;
              }
            }
          })}
        </div>
      </fieldset>
      {error && <p class="own-error" role="alert">{error}</p>}
      <div class="own-actions">
        <button type="submit" disabled={!draft.holderCandidateIds.length}>Add to form</button>
        <button type="button" onClick={dismiss}>Cancel</button>
      </div>
    </form>
  </dialog>;
}

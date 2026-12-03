import { useId, useLayoutEffect, useRef } from 'preact/hooks';
import { childEligibility } from '../engine/child-eligibility';

export type Eligibility = '' | 'yes' | 'no';

// Every way the page adds a child link asks the same question first. The late-heir example asks it
// here: Yes adds the child; No and Unknown send the edit anyway, and the engine refuses it with
// child_not_eligible or inheritance_unconfirmed and the catalogue's reason and fix. Cancel, or
// Escape, closes it with nothing sent.
export function LateHeirConfirm({ child, parent, answer, cancel }: {
  child: string;
  parent: string;
  answer: (eligible: Eligibility) => void;
  cancel: () => void;
}) {
  const id = useId();
  const dialog = useRef<HTMLDialogElement>(null);
  const question = useRef<HTMLParagraphElement>(null);
  useLayoutEffect(() => {
    const panel = dialog.current!;
    panel.showModal();
    question.current?.focus();
    return () => panel.close();
  }, []);
  return <dialog ref={dialog} class="edit-sheet late-heir-confirm" aria-labelledby={`${id}-title`}
    aria-describedby={`${id}-question`} onCancel={(event) => { event.preventDefault(); cancel(); }}>
    <header class="edit-sheet-header">
      <h2 id={`${id}-title`} class="panel-heading">Add a late heir</h2>
      <button type="button" onClick={cancel}>Cancel</button>
    </header>
    <p id={`${id}-question`} class="late-heir-question" tabIndex={-1} ref={question}>
      {childEligibility.question(child, parent)}
    </p>
    <div class="late-heir-answers" role="group" aria-labelledby={`${id}-question`}>
      <button type="button" onClick={() => answer('yes')}>Yes</button>
      <button type="button" onClick={() => answer('no')}>No</button>
      <button type="button" onClick={() => answer('')}>Unknown</button>
    </div>
  </dialog>;
}

import type { Refusal } from '../engine/protocol';

export function RefusalToast({ refusal, name, dismiss, heading = 'Edit stopped' }: {
  refusal: Refusal; name?: string; dismiss: () => void; heading?: string;
}) {
  return <article class="refusal-toast" role="alert">
    <div class="refusal-heading">
      <strong><span aria-hidden="true">!</span> {heading}</strong>
      <button type="button" onClick={dismiss}>Dismiss</button>
    </div>
    {name && <p>Death of {name}</p>}
    {refusal.reasons.map(({ code, reason, fix }, index) => <div key={index}>
      <code>{code}</code>
      <p>{reason}</p>
      <p>{fix}</p>
    </div>)}
  </article>;
}

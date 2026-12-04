import type { Refusal } from '../engine/protocol';

export function RefusalToast({ refusal, name, dismiss, heading = 'Edit stopped', onFix }: {
  refusal: Refusal; name?: string; dismiss: () => void; heading?: string; onFix?: () => void;
}) {
  return <article class="refusal-toast" role="alert">
    <div class="refusal-heading">
      <strong><span aria-hidden="true">!</span> {heading}</strong>
      <button type="button" onClick={dismiss}>Dismiss</button>
    </div>
    {name && <p>Death of {name}</p>}
    {refusal.reasons.map(({ code, reason, fix, about }, index) => <div key={index}>
      <code>{code}</code>
      {about && <p class="refusal-about">About {about}</p>}
      <p>{reason}</p>
      <p>{fix}</p>
    </div>)}
    {onFix && <button type="button" class="refusal-fix" onClick={onFix}>Fix this</button>}
  </article>;
}

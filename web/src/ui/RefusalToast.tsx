import { loopParts } from '../engine/loop';
import type { Refusal } from '../engine/protocol';
import { RefusalCodes } from './RefusalCodes';
import { RefusalLawLine } from './RefusalLawLine';

export function RefusalToast({ refusal, name, names, dismiss, heading = 'Edit stopped', onFix }: {
  refusal: Refusal; name?: string; names?: ReadonlyMap<string, string>; dismiss: () => void; heading?: string;
  onFix?: () => void;
}) {
  const { loop } = refusal.detail;
  const parts = loop && loopParts(loop, (id) => names?.get(id) ?? id);
  return <article class="refusal-toast" role="alert">
    <div class="refusal-heading">
      <strong><span aria-hidden="true">!</span> {heading}</strong>
      <button type="button" onClick={dismiss}>Dismiss</button>
    </div>
    {name && <p>Death of {name}</p>}
    {refusal.reasons.map(({ reason, fix, about, law }, index) => <div key={index}>
      {about && <p class="refusal-about">About {about}</p>}
      <p>{reason}</p>
      {law && <RefusalLawLine law={law} />}
      <p>{fix}</p>
    </div>)}
    {/* One added line, the shared wording above unchanged: the loop Relate found. */}
    {parts && <p class="refusal-loop" data-refusal-loop>Loop Relate found, new link dashed:{' '}
      <code class="refusal-loop-path"><span>({parts[0].from})</span>{parts.map(({ rel, proposed, to }, index) => <span key={index}>
        {proposed ? <span class="refusal-new-link"><span class="visually-hidden"> new link </span>{rel}</span> : rel}({to})
      </span>)}</code></p>}
    <RefusalCodes codes={refusal.reasons.map(({ code }) => code)} />
    {onFix && <button type="button" class="refusal-fix" onClick={onFix}>Fix this</button>}
  </article>;
}

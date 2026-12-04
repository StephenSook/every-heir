import { useEffect, useRef, useState } from 'preact/hooks';
import type { Holding } from '../engine/verify';
import { answerText, dateText, unclearAnswer } from './answer';

export function AnswerHeadline({ title, asof, beforeDeaths = false, rows, unclear, editStopped }: {
  title: string; asof?: string; rows: Holding[]; unclear: boolean; editStopped: boolean;
  // The replay's first step: the first holding, before any recorded death, with no date named.
  beforeDeaths?: boolean;
}) {
  const answer = unclear ? unclearAnswer : answerText(rows);
  const [announced, setAnnounced] = useState('');
  const mounted = useRef(false);
  useEffect(() => {
    if (!mounted.current) {
      mounted.current = true;
      return;
    }
    if (unclear) {
      setAnnounced('');
      return;
    }
    const timer = window.setTimeout(() => setAnnounced(beforeDeaths ? `Before any recorded death. ${answer}`
      : asof ? `As of ${dateText(asof)}. ${answer}` : answer), 400);
    return () => window.clearTimeout(timer);
  }, [asof, beforeDeaths, answer, unclear]);

  return <>
    <div class="land-case">
      <p class="case-label">{title}</p>
      <p class="case-label">{asof && !beforeDeaths ? <>As of <time dateTime={asof}>{dateText(asof)}</time></> : 'Before any recorded death'}</p>
    </div>
    <h1 class={asof ? 'land-answer' : undefined} tabIndex={-1}>
      {asof && <span class="land-answer-sizer" aria-hidden="true" data-label={unclearAnswer} />}
      <span>{answer}</span>
    </h1>
    {editStopped && <p class="land-stopped-band">Not updated. Shares unchanged.</p>}
    <p class="visually-hidden" aria-live="polite">{!unclear && announced}</p>
  </>;
}

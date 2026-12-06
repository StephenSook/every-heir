import type { ComponentChildren } from 'preact';
import { useEffect, useRef, useState } from 'preact/hooks';
import type { Holding } from '../engine/verify';
import { answerText, dateText, notWorkedOutAnswer, unclearAnswer } from './answer';
import { CasePicker } from './CasePicker';
import type { MenuAction } from './CommandMenu';

export function AnswerHeadline({ title, context, asof, beforeDeaths = false, rows, unclear, stopped = false, editStopped, chip, families }: {
  title: string; context?: string; asof?: string; rows: Holding[]; unclear: boolean; editStopped: boolean;
  families?: MenuAction[];
  // No death could be worked out, so a count of the first holders would read as an answer.
  stopped?: boolean;
  // Shown on the date line on a desktop and on its own line under the answer on a phone. CSS
  // hides one copy at each width, so a screen reader meets one link.
  chip?: ComponentChildren;
  // The replay's first step: the first holding, before any recorded death, with no date named.
  beforeDeaths?: boolean;
}) {
  const answer = unclear ? unclearAnswer : stopped ? notWorkedOutAnswer : answerText(rows);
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
      {families ? <CasePicker title={title} families={families} /> : <p class="case-label">{title}</p>}
      <p class="case-label">{asof && !beforeDeaths ? <>As of <time dateTime={asof}>{dateText(asof)}</time></> : 'Before any recorded death'}</p>
      {chip && <div class="case-chip-desktop">{chip}</div>}
      {context && <p class="land-context">{context}</p>}
    </div>
    <h1 class={asof ? 'land-answer' : undefined} tabIndex={-1}>
      {asof && <span class="land-answer-sizer" aria-hidden="true" data-label={unclearAnswer} />}
      <span>{answer}</span>
    </h1>
    {editStopped && <p class="land-stopped-band">Not updated. Shares unchanged.</p>}
    <p class="visually-hidden" aria-live="polite">{!unclear && announced}</p>
    {chip && <div class="case-chip-phone">{chip}</div>}
  </>;
}

import { useEffect, useRef, useState } from 'preact/hooks';
import type { Holding } from '../engine/verify';
import { answerText, dateText } from './answer';

export function AnswerHeadline({ title, asof, rows, editStopped }: {
  title: string; asof: string; rows: Holding[]; editStopped: boolean;
}) {
  const answer = answerText(rows);
  const [announced, setAnnounced] = useState('');
  const mounted = useRef(false);
  useEffect(() => {
    if (!mounted.current) {
      mounted.current = true;
      return;
    }
    const timer = window.setTimeout(() => setAnnounced(`As of ${dateText(asof)}. ${answer}`), 400);
    return () => window.clearTimeout(timer);
  }, [asof, answer]);

  return <>
    <div class="land-case">
      <p class="case-label">{title}</p>
      <p class="case-label">As of <time dateTime={asof}>{dateText(asof)}</time></p>
    </div>
    <h1 tabIndex={-1}>{answer}</h1>
    {editStopped && <p class="land-stopped-band">Not updated. Shares unchanged.</p>}
    <p class="visually-hidden" aria-live="polite">{announced}</p>
  </>;
}

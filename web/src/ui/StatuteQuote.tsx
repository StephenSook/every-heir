import { useId, useState } from 'preact/hooks';
import type { Statute } from '../engine/paths';

export function StatuteQuote({ statute, newTab = false, clamp = false }: { statute: Statute; newTab?: boolean; clamp?: boolean }) {
  const { cite, key, reading_text, text, url } = statute;
  const reading = useId();
  const [expanded, setExpanded] = useState(false);
  return <div class="statute-quote">
    <a href={url} target={newTab ? '_blank' : undefined} rel={newTab ? 'noreferrer' : undefined}>{cite}</a>
    <blockquote id={clamp ? reading : undefined} class={clamp && !expanded ? 'statute-preview' : undefined}
      cite={url} data-quote-key={key}>{reading_text}</blockquote>
    {clamp && <button type="button" aria-expanded={expanded} aria-controls={reading} onClick={() => setExpanded(!expanded)}>
      {expanded ? 'Show less' : 'Read the full rule'}
    </button>}
    <details class="statute-scan">
      <summary>Text as scanned</summary>
      <blockquote cite={url} data-scanned-text="">{text}</blockquote>
    </details>
  </div>;
}

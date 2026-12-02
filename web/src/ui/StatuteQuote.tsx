import type { Statute } from '../engine/paths';

export function StatuteQuote({ statute, newTab = false }: { statute: Statute; newTab?: boolean }) {
  const { cite, key, reading_text, text, url } = statute;
  return <div class="statute-quote">
    <a href={url} target={newTab ? '_blank' : undefined} rel={newTab ? 'noreferrer' : undefined}>{cite}</a>
    <blockquote cite={url} data-quote-key={key}>{reading_text}</blockquote>
    <details class="statute-scan">
      <summary>Text as scanned</summary>
      <blockquote cite={url} data-scanned-text="">{text}</blockquote>
    </details>
  </div>;
}

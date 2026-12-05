import { heirStatementSource, type HeirStatement } from './heir-statements';
import { legalHelp } from './legal-help';

/** The "no other heirs" lines for the family to confirm, from the petition form's sample statements. */
export function NoOtherHeirs({ statements }: { statements: readonly HeirStatement[] }) {
  if (!statements.length) return null;
  const { publisher, quotes, url } = heirStatementSource;
  return <section class="worksheet-heirs" data-worksheet-heirs>
    <h2>No other heirs</h2>
    <p>The record holds only who was entered. On the printed worksheet, mark each box once the family confirms it. Not legal advice.</p>
    <ul>{statements.map(({ person, kind, record, confirm }) => <li key={`${person}/${kind}`} data-heir-statement={`${person}/${kind}`}>
      <p data-heir-record>{record}</p>
      <p data-heir-confirm><span class="worksheet-check" aria-hidden="true">☐</span> To confirm: {confirm}</p>
    </li>)}</ul>
    <details class="worksheet-sources">
      <summary>Source</summary>
      <p><a href={url} target="_blank" rel="noopener noreferrer">{publisher}</a></p>
      <ul>{quotes.map((quote) => <li key={quote} data-heir-source-quote>"{quote}"</li>)}</ul>
      <p>Read December 5, 2026.</p>
    </details>
  </section>;
}

/** Free legal help in Georgia, each link on its own line, with the sentence on its page that says it is free. */
export function LegalHelp() {
  return <section class="worksheet-help" data-worksheet-help>
    <h2>Free legal help</h2>
    <ul>{legalHelp.map(({ key, name, note, url }) => <li key={key} data-legal-help={key}>
      <p><a href={url} target="_blank" rel="noopener noreferrer">{name}</a></p>
      <p>{note}</p>
    </li>)}</ul>
    <details class="worksheet-sources">
      <summary>Sources</summary>
      <ul>{legalHelp.map(({ key, name, quotes, url }) => <li key={key} data-legal-help-source={key}>
        <a href={url} target="_blank" rel="noopener noreferrer">{name}</a>: {quotes.map((quote) => `"${quote}"`).join(' ')}
      </li>)}</ul>
      <p>Read December 5, 2026.</p>
    </details>
  </section>;
}

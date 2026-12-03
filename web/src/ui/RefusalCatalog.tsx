import { Fragment } from 'preact';
import { refusalCount, refusalGroups } from './refusal-catalog';

// docs/refusals.md is written from the same docs/refusals.json by scripts/write_refusals_md.py.
const refusalsDoc = 'https://github.com/StephenSook/every-heir/blob/main/docs/refusals.md';

// A code may wrap after each underscore, never inside a word.
function breakableCode(code: string) {
  return code.split(/(?<=_)/).map((piece, index) => <Fragment key={index}>{index > 0 && <wbr />}{piece}</Fragment>);
}

export function RefusalCatalog() {
  return <details class="record-disclosure">
    <summary>Every refusal and what to do ({refusalCount})</summary>
    <p>The same list is <a href={refusalsDoc} target="_blank" rel="noopener noreferrer">docs/refusals.md</a> in the
      repository.</p>
    {/* Explicit roles keep these tables tables to assistive tech when a phone stacks each row
        into a card (records.css). */}
    {refusalGroups.map(({ when, heading, rows }) => <table class="record-table refusal-table" role="table" key={when}>
      <caption>{heading}</caption>
      <thead role="rowgroup">
        <tr role="row">
          <th scope="col" role="columnheader">Code</th>
          <th scope="col" role="columnheader">Why</th>
          <th scope="col" role="columnheader">What to do</th>
        </tr>
      </thead>
      <tbody role="rowgroup">
        {rows.map(({ code, reason, fix }) => <tr key={code} role="row">
          <th scope="row" role="rowheader"><code>{breakableCode(code)}</code></th>
          <td role="cell" data-label="Why">{reason}</td>
          <td role="cell" data-label="What to do">{fix}</td>
        </tr>)}
      </tbody>
    </table>)}
  </details>;
}

import { refusalCount, refusalGroups } from './refusal-catalog';

// docs/refusals.md is written from the same docs/refusals.json by scripts/write_refusals_md.py.
const refusalsDoc = 'https://github.com/StephenSook/every-heir/blob/main/docs/refusals.md';

export function RefusalCatalog() {
  return <details class="record-disclosure">
    <summary>Every refusal and what to do ({refusalCount})</summary>
    <p>The same list is <a href={refusalsDoc} target="_blank" rel="noopener noreferrer">docs/refusals.md</a> in the
      repository.</p>
    {refusalGroups.map(({ when, heading, rows }) => <table class="record-table" key={when}>
      <caption>{heading}</caption>
      <thead>
        <tr>
          <th scope="col">Code</th>
          <th scope="col">Why</th>
          <th scope="col">What to do</th>
        </tr>
      </thead>
      <tbody>
        {rows.map(({ code, reason, fix }) => <tr key={code}>
          <th scope="row"><code>{code}</code></th>
          <td>{reason}</td>
          <td>{fix}</td>
        </tr>)}
      </tbody>
    </table>)}
  </details>;
}

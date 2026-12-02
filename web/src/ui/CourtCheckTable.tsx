import rawEvidence from '../evidence/court.json?raw';
import { parseExactJson } from '../engine/rational';

type Figure = { label: string; quote: string; court: string | null; graph: string | null;
  verdict: string; codes: string[]; equal_split: string | null; equal_split_verdict: string };
type CourtEvidence = { blocks: string[][]; cases: { cite: string; url: string; verdict: string; figures: Figure[] }[] };
const evidence = parseExactJson(rawEvidence) as CourtEvidence;

export function CourtCheckTable() {
  return <>
    <div class="court-ledger">
      {evidence.blocks.map(([heading, ...lines]) => <section data-court-block key={heading}>
        <h2>{heading}</h2>
        {lines.map((line) => <p key={line}>{line}</p>)}
      </section>)}
    </div>
    <details class="record-disclosure">
      <summary>Compare court figures</summary>
      {evidence.cases.map(({ cite, url, verdict, figures }) => <section class="court-case" key={cite}>
        <h2><a href={url} target="_blank" rel="noreferrer">{cite}</a></h2>
        <p class="record-label">{verdict === 'mismatched' ? 'Differs' : verdict}</p>
        {figures.length > 0 && <table class="record-table court-figures">
          <caption>Figures from {cite}</caption>
          <thead><tr><th scope="col">Figure</th><th scope="col">Court</th><th scope="col">Engine</th><th scope="col">Equal split</th></tr></thead>
          <tbody>{figures.map((figure, index) => <tr key={index}>
            <th scope="row">{figure.label}<blockquote>{figure.quote}</blockquote></th>
            <td>{figure.court ?? 'Open'}</td>
            <td>{figure.graph ?? 'No share'}
              <small>{figure.verdict === 'mismatched' ? 'Differs' : figure.verdict}</small>
              {figure.codes.length > 0 && <small>{figure.codes.join(', ')}</small>}
            </td>
            <td>{figure.equal_split ?? 'No share'}<small>{figure.equal_split_verdict}</small></td>
          </tr>)}</tbody>
        </table>}
      </section>)}
    </details>
  </>;
}

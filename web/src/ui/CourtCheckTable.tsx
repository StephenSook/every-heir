import type { ComponentChildren } from 'preact';
import rawEvidence from '../evidence/court.json?raw';
import { parseExactJson } from '../engine/rational';

type Figure = { label: string; quote: string; court: string | null; graph: string | null;
  verdict: string; codes: string[]; equal_split: string | null; equal_split_verdict: string };
type Counts = { decided_total: bigint; decided_matched: bigint; decided_mismatched: bigint; decided_refused: bigint };
type CourtEvidence = {
  sealed: Counts;
  development: Counts;
  equal_split: { matched: bigint; total: bigint };
  output: string;
  cases: { cite: string; url: string; verdict: string; figures: Figure[] }[];
};
const evidence = parseExactJson(rawEvidence) as CourtEvidence;

function CourtScore({ heading, counts, children }: { heading: string; counts: Counts; children?: ComponentChildren }) {
  return <section data-court-block>
    <h2>{heading}</h2>
    <p class="court-score"><strong>{String(counts.decided_matched)} of {String(counts.decided_total)}</strong> court figures matched.</p>
    <p>{String(counts.decided_mismatched)} wrong. {String(counts.decided_refused)} refused{counts.decided_refused > 0n && ' with a reason'}.</p>
    {children}
  </section>;
}

export function CourtCheckTable() {
  return <>
    <div class="court-ledger">
      <CourtScore heading="Sealed court check" counts={evidence.sealed}>
        <p class="court-baseline">Equal split: <strong>{String(evidence.equal_split.matched)} of {String(evidence.equal_split.total)}</strong></p>
        <p>Sealed means the engine answers were saved before the court answers were added.</p>
      </CourtScore>
      <CourtScore heading="Development check: Reed v. Norman" counts={evidence.development} />
    </div>
    <details class="record-disclosure">
      <summary>Exact output of everyheir check-opinions</summary>
      <pre class="exact-output" data-court-output><code>{evidence.output}</code></pre>
    </details>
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

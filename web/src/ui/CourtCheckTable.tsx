import type { ComponentChildren } from 'preact';
import { useLayoutEffect, useRef } from 'preact/hooks';
import rawEvidence from '../evidence/court.json?raw';
import { parseExactJson } from '../engine/rational';
import { familyRoute } from './router';

const verdictIcons = {
  matched: 'M3 8l3 3 7-7',
  refused: 'M4 12l8-8 M13 8a5 5 0 1 1-10 0 5 5 0 0 1 10 0Z',
  'no decided figures': 'M3 8h10',
  mismatched: 'M4 4l8 8 M12 4l-8 8',
};
const setLabels = { development: 'Development', 'held-out': 'Held-out' };
type Figure = { label: string; quote: string; court: string | null; graph: string | null;
  verdict: string; codes: string[]; equal_split: string | null; equal_split_verdict: string };
type Counts = { decided_total: bigint; decided_matched: bigint; decided_mismatched: bigint; decided_refused: bigint };
type CourtEvidence = {
  sealed: Counts;
  development: Counts;
  equal_split: { matched: bigint; total: bigint };
  output: string;
  cases: { cite: string; url: string; verdict: keyof typeof verdictIcons; figures: Figure[] }[];
};
const evidence = parseExactJson(rawEvidence) as CourtEvidence;
// Vite needs literal glob patterns, so both reads repeat them.
const exportSets = import.meta.glob<string>([
  '../../../data/export/*.json',
  '!../../../data/export/schema.json',
  '!../../../data/export/rules-only.json',
], { import: 'set', eager: true });
const exportTitles = import.meta.glob<string>([
  '../../../data/export/*.json',
  '!../../../data/export/schema.json',
  '!../../../data/export/rules-only.json',
], { import: 'title', eager: true });
// An export title is the case name and a parenthesis ("Reed v. Norman (Ga. 1924)"); a citation
// is the case name and a reporter ("Reed v. Norman, 157 Ga. 183 (1924)").
const exportByCase = new Map(Object.entries(exportTitles).map(([path, title]) => [
  title.replace(/ \([^()]*\)$/, ''),
  { set: exportSets[path], familyId: path.slice(path.lastIndexOf('/') + 1, -'.json'.length) },
]));
const cases = evidence.cases.map((courtCase) => {
  const family = exportByCase.get(courtCase.cite.replace(/, \d.*$/, ''));
  if (!family || (family.set !== 'development' && family.set !== 'held-out')) {
    throw new Error(`Missing or invalid family export set for ${courtCase.cite}.`);
  }
  return { ...courtCase, familyId: family.familyId, setLabel: setLabels[family.set] };
});

function CourtScore({ heading, counts, children }: { heading: string; counts: Counts; children?: ComponentChildren }) {
  return <section data-court-block>
    <h2>{heading}</h2>
    <p class="court-score"><strong>{String(counts.decided_matched)} of {String(counts.decided_total)}</strong> court figures matched.</p>
    <p>{String(counts.decided_mismatched)} wrong. {String(counts.decided_refused)} refused{counts.decided_refused > 0n && ' with a reason'}.</p>
    {children}
  </section>;
}

export function CourtCheckTable({ caseId }: { caseId: string | null }) {
  const compare = useRef<HTMLDetailsElement>(null);
  const target = useRef<HTMLHeadingElement>(null);
  useLayoutEffect(() => {
    const heading = target.current;
    if (!heading || !compare.current) return;
    compare.current.open = true;
    const frame = requestAnimationFrame(() => {
      heading.focus({ preventScroll: true });
      heading.scrollIntoView({ block: 'center' });
    });
    return () => cancelAnimationFrame(frame);
  }, [caseId]);

  return <>
    <div class="court-ledger">
      <CourtScore heading="Sealed court check" counts={evidence.sealed}>
        {/* The sealed record has no equal-split count; this one is from the rerun (not blind). */}
        <p class="court-baseline">Equal split in the rerun with the current engine: <strong>{String(evidence.equal_split.matched)} of {String(evidence.equal_split.total)}</strong></p>
        <p>Sealed means the engine answers were saved before the court answer file was added.</p>
      </CourtScore>
      <CourtScore heading="Development check: Reed v. Norman" counts={evidence.development} />
    </div>
    <details class="record-disclosure">
      <summary>Last lines of <code class="summary-command">everyheir check-opinions</code></summary>
      <pre class="exact-output" data-court-output><code>{evidence.output}</code></pre>
    </details>
    <details class="record-disclosure" ref={compare}>
      <summary>Compare court figures</summary>
      {cases.map(({ cite, url, verdict, figures, familyId, setLabel }) => (
        <section class="court-case" key={familyId}>
          <h2 tabIndex={-1} ref={familyId === caseId ? target : undefined}>
            <a href={url} target="_blank" rel="noreferrer">{cite}</a>
          </h2>
          <p class="court-case-labels">
            <span class="court-verdict">
              <svg aria-hidden="true" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5">
                <path d={verdictIcons[verdict]} />
              </svg>
              {verdict === 'mismatched' ? 'differs' : verdict}
            </span>
            <span class="court-set">{setLabel}</span>
            <a href={familyRoute('/', familyId)}>Open on the land</a>
            {verdict === 'no decided figures' && <span>No court figure to check</span>}
          </p>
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
        </section>
      ))}
    </details>
  </>;
}

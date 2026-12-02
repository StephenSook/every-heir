import manifest from '../../../data/MANIFEST.sha256?raw';
import type { FamilyExport, Person } from '../engine/export-types';
import type { Snapshot } from '../engine/protocol';
import type { Share } from '../engine/rational';
import { dateText } from './answer';
import { ActionBlock } from './ActionBlock';
import { ownerStatus, signatureLimit } from './SignatureList';

const storeHash = manifest.split('\n').find((line) => line.endsWith('  data/every-heir.rl'))?.split(' ')[0];

function decimal({ num, den }: Share) {
  const whole = num / den;
  let remainder = num % den;
  let digits = '';
  while (remainder && digits.length < 8) {
    remainder *= 10n;
    digits += String(remainder / den);
    remainder %= den;
  }
  return `${remainder ? '~' : ''}${whole}${digits ? `.${digits}` : ''}`;
}

export function Worksheet({ family, people, asof, snapshot, failed, edited }: {
  family: FamilyExport;
  people: ReadonlyMap<string, Person>;
  asof: string;
  snapshot?: Snapshot;
  failed: boolean;
  edited: boolean;
}) {
  const rows = snapshot?.rows ?? [];
  return <article class="record-page worksheet" data-worksheet>
    <header class="worksheet-heading">
      <p class="case-label">{family.title}{edited && ' · Edited family'}</p>
      <h1 tabIndex={-1}>Worksheet</h1>
      <p>As of <time dateTime={asof}>{dateText(asof)}</time></p>
      <p class="record-label">Relate {family.relate_version} · Source store SHA-256 <code>{storeHash}</code></p>
      <p>Information, not legal advice. Bring this worksheet to a lawyer.</p>
      {snapshot && <ActionBlock class="record-action" onClick={() => window.print()}>Print worksheet</ActionBlock>}
    </header>
    {!snapshot ? <p>{failed ? 'The shares could not be read.' : 'Reading shares'}</p>
      : rows.length === 0 ? <p>No recorded owners.</p>
      : <>
        <table class="record-table worksheet-shares">
          <caption>Owner shares</caption>
          <thead><tr><th scope="col">Owner</th><th scope="col">Share</th><th scope="col">Decimal</th></tr></thead>
          <tbody>{rows.map((row) => <tr key={`${row.tract}/${row.owner}`}>
            <th scope="row">{people.get(row.owner)?.name ?? row.owner}</th>
            <td>{row.num}/{row.den}</td>
            <td>{decimal(row)}</td>
          </tr>)}</tbody>
        </table>
        <p class="record-limit">{signatureLimit}</p>
        {rows.map((row) => {
          const lines = snapshot.paths.find(({ owner, tract }) => owner === row.owner && tract === row.tract)?.lines ?? [];
          const { missing } = ownerStatus(row, people.get(row.owner), snapshot);
          return <section class="worksheet-owner" data-worksheet-owner={row.owner} key={`${row.tract}/${row.owner}`}>
            <h2>{people.get(row.owner)?.name ?? row.owner} <small>{row.num}/{row.den}</small></h2>
            <div class="worksheet-address"><span>Address ____________________</span><span>Age _____</span></div>
            {lines.map(({ start, initial, steps, product }, index) => <div data-worksheet-line key={index}>
              <h3>Path {index + 1} · {product.num}/{product.den}</h3>
              <p>{people.get(start)?.name ?? start} · {initial.num}/{initial.den}</p>
              {steps.length ? <ol>{steps.map(({ to, share, statute }) => <li key={to}>
                <p>{people.get(to)?.name ?? to} · {share.num}/{share.den}</p>
                <a href={statute.url}>{statute.cite}</a>
                <blockquote cite={statute.url}>{statute.text}</blockquote>
              </li>)}</ol> : <p>Original holding from the court record.</p>}
            </div>)}
            <p><strong>Facts still missing.</strong> {missing || 'No missing fact recorded for this date.'}</p>
          </section>;
        })}
      </>}
  </article>;
}

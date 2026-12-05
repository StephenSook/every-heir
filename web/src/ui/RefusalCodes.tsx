import { Fragment } from 'preact';

// A refusal card's engine codes, under one closed Details: the reasons above say what stopped in
// words, and the codes are there for anyone matching them to the catalogue on the check page.
export function RefusalCodes({ codes }: { codes: readonly string[] }) {
  const unique = [...new Set(codes)];
  return <details class="refusal-codes" data-refusal-codes>
    <summary>Details</summary>
    <p>{unique.length === 1 ? 'Code' : 'Codes'}: {unique.map((code, index) => <Fragment key={code}>
      {index > 0 && ', '}<code>{code}</code></Fragment>)}</p>
  </details>;
}

import { Fragment } from 'preact';

// Engine codes, each once, for anyone matching them to the catalogue on the check page.
export function CodeList({ codes }: { codes: readonly string[] }) {
  const unique = [...new Set(codes)];
  return <p data-code-list>{unique.length === 1 ? 'Code' : 'Codes'}: {unique.map((code, index) => <Fragment key={code}>
    {index > 0 && ', '}<code>{code}</code></Fragment>)}</p>;
}

// A refusal card's engine codes, under one closed Details: the reasons above say what stopped in
// words.
export function RefusalCodes({ codes }: { codes: readonly string[] }) {
  return <details class="refusal-codes" data-refusal-codes>
    <summary>Details</summary>
    <CodeList codes={codes} />
  </details>;
}

import { opinionPage } from './court-families';

// The statute that decides a refusal, where one does: the one sentence it turns on, quoted verbatim,
// and the quote's cite as a link to its source. Between a stop card's reason and its fix. A quote
// whose row is not at hand shows its sentence alone.
export type LawLine = { sentence: string; cite?: string; url?: string };

export function RefusalLawLine({ law }: { law: LawLine }) {
  return <p class="refusal-law" data-refusal-law>
    <q>{law.sentence}</q>
    {law.cite && law.url && <>{' '}<a href={opinionPage(law.url)} target="_blank" rel="noreferrer">{law.cite}</a></>}
  </p>;
}

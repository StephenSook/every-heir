import type { BothWays as Ways } from '../engine/protocol';
import { BothWays } from './BothWays';
import { ElectionFix, type RecordElection } from './ElectionFix';
import { CodeList } from './RefusalCodes';
import { RefusalLawLine, type LawLine } from './RefusalLawLine';
import { deathNotWorkedOut, deathOf, deathRefusalFix, nextStepText } from './refusal-text';
import { groupedReasons } from './stop-reasons';
import { notWorkedOutFor } from './to-settle-text';

// One dark stop card per death the engine could not work out: the reason for each refusal code from
// docs/refusals.json, its fix, and the code itself, in plain sight at the end of the reason. It is on
// the page from the start, so it is not an alert.
export function StoppedDeath({ person, name, codes, about, laws = [], typedIn, toSettle, messages, fixes, recordElection,
  bothWays, names }: {
  person: string;
  name: string;
  codes: string[];
  // An own family's stopped death says who each reason is about, index for index with codes.
  about: (string | null)[];
  // The statute that decides each code, where one does, index for index with codes.
  laws?: readonly (LawLine | null)[];
  typedIn: boolean;
  // A court family's lines for what would settle the rest and the estates waiting on it (to-settle-text.ts).
  toSettle?: readonly string[];
  // A court family's own reasons for each code, naming its people, where its export gives them
  // (to-settle-text.ts recordedMessages); otherwise the catalog's sentence.
  messages?: ReadonlyMap<string, readonly string[]>;
  // And its own fix for each code, where its export gives one; otherwise the catalog's.
  fixes?: ReadonlyMap<string, string>;
  // A court family's way to record the election an unknown-election stop asks for (ElectionFix.tsx).
  recordElection?: RecordElection;
  // A court family's death that stops on one question with two answers: each answer worked out
  // (BothWays.tsx), with the names its heirs go by.
  bothWays?: Ways;
  names?: ReadonlyMap<string, string>;
}) {
  // A typed-in family's later death with nothing entered after it yet: a calm next step, not a stop card.
  const next = nextStepText(name, codes, typedIn);
  if (next) return <p class="land-next-step" data-stopped-death={person} data-next-step>{next}</p>;
  return <article class="refusal-toast land-stop" data-stopped-death={person}>
    {[...new Set(codes)].map((code) => {
      const who = codes.flatMap((other, index) => other === code && about[index] ? [about[index]!] : []);
      const fix = fixes?.get(code) ?? deathRefusalFix(code, typedIn);
      const law = codes.map((other, index) => other === code ? laws[index] : null).find(Boolean);
      return <div key={code} class="land-stop-reason">
        {/* One message reads as one line. Several for one code that say the same thing about different
            people read as one sentence naming them all, and the rest as a short list. */}
        {(() => {
          const said = messages?.get(code);
          if (!said?.length) return <p>{deathNotWorkedOut(name, code, typedIn)}</p>;
          if (said.length === 1) return <p>{notWorkedOutFor(name, said)}</p>;
          const reasons = groupedReasons(code, said);
          if (reasons.length === 1) return <p>{deathOf(name, true)} is not worked out. {reasons[0]}</p>;
          return <><p>{deathOf(name, true)} is not worked out for {reasons.length} reasons:</p>
            <ul class="land-stop-messages">{reasons.map((reason, index) => <li key={index}>{reason}</li>)}</ul></>;
        })()}
        {who.length > 0 && <p class="refusal-about">About {who.join(', ')}</p>}
        {law && <RefusalLawLine law={law} />}
        {fix && <p>{fix}</p>}
        {/* Only where the era's rule covers the spouse: a husband under a widow-only rule has no
            election to add (spouse_not_covered), and a typed-in family has its own election field. */}
        {code === 'election_unknown' && !codes.includes('spouse_not_covered') && !typedIn && recordElection
          && <ElectionFix person={person} {...recordElection} />}
        {/* The engine's code for this reason, for matching it to the catalogue on the check page. */}
        <CodeList codes={[code]} />
      </div>;
    })}
    {/* The record's state, not the shown date's. */}
    {toSettle && toSettle.length > 0 && <div class="land-to-settle" data-to-settle>
      {toSettle.map((line, index) => <p key={index}>{index === 0 && <><strong>In the record:</strong>{' '}</>}{line}</p>)}
    </div>}
    {/* What-ifs after the record's own line, so the record reads first. */}
    {bothWays && !typedIn && <BothWays ways={bothWays} person={person} names={names ?? new Map()} />}
  </article>;
}

import { RefusalCodes } from './RefusalCodes';
import { deathNotWorkedOut, deathRefusalFix, nextStepText } from './refusal-text';

// One dark stop card per death the engine could not work out: the reason for each refusal code from
// docs/refusals.json and its fix, with the codes under Details. It is on the page from the start, so it is not an alert.
export function StoppedDeath({ person, name, codes, about, typedIn }: {
  person: string;
  name: string;
  codes: string[];
  // An own family's stopped death says who each reason is about, index for index with codes.
  about: (string | null)[];
  typedIn: boolean;
}) {
  // A typed-in family's later death with nothing entered after it yet: a calm next step, not a stop card.
  const next = nextStepText(name, codes, typedIn);
  if (next) return <p class="land-next-step" data-stopped-death={person} data-next-step>{next}</p>;
  return <article class="refusal-toast land-stop" data-stopped-death={person}>
    {[...new Set(codes)].map((code) => {
      const who = codes.flatMap((other, index) => other === code && about[index] ? [about[index]!] : []);
      const fix = deathRefusalFix(code, typedIn);
      return <div key={code} class="land-stop-reason">
        <p>{deathNotWorkedOut(name, code, typedIn)}</p>
        {who.length > 0 && <p class="refusal-about">About {who.join(', ')}</p>}
        {fix && <p>{fix}</p>}
      </div>;
    })}
    <RefusalCodes codes={codes} />
  </article>;
}

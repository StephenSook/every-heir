import type { FamilyExport } from '../engine/export-types';
import { deathNotWorkedOut } from './refusal-text';
import type { LawLine } from './RefusalLawLine';
import { notWorkedOutFor, recordedMessages } from './to-settle-text';

type Stopped = { person: string; codes: string[]; laws?: (LawLine | null)[] };

/** Why each open estate in a what-if is not worked out: each code it stopped on, with that code's law
 * where one rule decides it, or, for a death the record never listed (no codes), that it is not worked
 * out. A family the user typed in is worded as theirs, not the court record's. The death a court
 * family's export records as refused (`recorded`, its to_settle), stopped on the same codes, takes the
 * engine's own messages, which name its people, in place of the catalogue's general sentence. */
export function openReasons(owners: readonly string[], stopped: readonly Stopped[], names: ReadonlyMap<string, string>,
  privateFamily = false, recorded?: FamilyExport['to_settle']) {
  return owners.flatMap((owner) => {
    const name = names.get(owner) ?? owner;
    const { codes = [], laws = [] } = stopped.find(({ person }) => person === owner) ?? {};
    const said = recordedMessages(recorded, owner, codes);
    return codes.length ? [...new Set(codes)].map((code) => ({
      key: `${owner}/${code}`, text: said?.get(code) ? notWorkedOutFor(name, said.get(code)!) : deathNotWorkedOut(name, code, privateFamily),
      law: codes.map((other, index) => other === code ? laws[index] : null).find(Boolean) ?? undefined,
    })) : [{ key: owner, law: undefined, text: privateFamily ? `${name}'s estate is not worked out.`
      : `The court record does not work out ${name}'s estate.` }];
  });
}

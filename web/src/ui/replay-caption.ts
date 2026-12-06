import { deathWhen } from './land-context';

// One line for the latest death up to the date on screen, from the record: who died, when the record
// says, and where this land's shares went. A death with more heirs than fit on a line says how many;
// the family chart below names them all.
export type CaptionDeath = {
  name: string;
  from: string;
  to: string;
  // The worked-out shares; none when the estate is not worked out; null when none of this land
  // passed at the death (an edit can put a death before its person held any).
  shares: readonly { name: string; num: string; den: string }[] | null;
};

const listed = new Intl.ListFormat('en-US');
const namedHeirs = 3;

export function replayCaption(deaths: readonly CaptionDeath[]): string {
  return deaths.map(({ name, from, to, shares }) => {
    const passed = shares === null ? 'None of this land passed at that death.'
      : shares.length === 0 ? `${name}'s estate is not worked out.`
        : shares.length <= namedHeirs ? `${listed.format(shares.map((share) => `${share.num}/${share.den} to ${share.name}`))}.`
          : `Shares passed to ${shares.length} heirs.`;
    return `${name} died ${deathWhen(from, to)}. ${passed}`;
  }).join(' ');
}

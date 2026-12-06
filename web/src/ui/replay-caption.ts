// One line per death the replay has just reached, from the record: who died, where the shares went,
// and the Georgia law the death was worked out under. A death with more heirs than fit on a line
// says how many; the family chart below names them all.
export type CaptionDeath = {
  name: string;
  year: string;
  // The worked-out shares, or none when the death is not worked out.
  shares: readonly { name: string; num: string; den: string }[];
  // The rule era's title, as the path panel shows it.
  era?: string;
};

const listed = new Intl.ListFormat('en-US');
const namedHeirs = 3;

export function replayCaption(deaths: readonly CaptionDeath[]): string {
  return deaths.map(({ name, year, shares, era }) => {
    const passed = shares.length === 0 ? `${name}'s estate is not worked out.`
      : shares.length <= namedHeirs ? `${listed.format(shares.map((share) => `${share.num}/${share.den} to ${share.name}`))}.`
        : `Shares passed to ${shares.length} heirs.`;
    // The era's name, before its summary: "Code of 1863 through the Code of 1933".
    const law = era ? era.split(': ')[0].replace(/\.$/, '') : '';
    return `${year}: ${name} died. ${passed}${law && shares.length ? ` Law: ${law}.` : ''}`;
  }).join(' ');
}

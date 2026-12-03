import refusalText from '../../../docs/refusals.json' with { type: 'json' };

type RefusalRow = (typeof refusalText.refusals)[number];

// The groups and headings scripts/write_refusals_md.py uses for docs/refusals.md, in its order.
const groups = [
  ['phone_store', 'When the app checks its data'],
  ['entry', 'While you enter the family'],
  ['settle', 'When a death is settled'],
  ['holdings', 'When shares are read for a date'],
  ['court_check', 'When the shares are checked against a court'],
  ['model_tool', 'When a model calls a tool'],
] as const;
const knownGroups = new Set<string>(groups.map(([when]) => when));

export function groupRefusals(refusals: readonly RefusalRow[]) {
  for (const { code, when } of refusals) {
    if (when.length === 0 || when.some((group) => !knownGroups.has(group))) {
      throw new Error(`Invalid refusal groups ${JSON.stringify(when)} for ${code}`);
    }
  }

  const ordered = [...refusals].sort((a, b) => {
    if (a.code === b.code) return 0;
    return a.code < b.code ? -1 : 1;
  });
  return groups.map(([when, heading]) => ({
    when,
    heading,
    rows: ordered.filter((row) => row.when.includes(when)),
  }));
}

export const refusalCount = refusalText.refusals.length;
export const refusalGroups = groupRefusals(refusalText.refusals);

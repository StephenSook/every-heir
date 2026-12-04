import type { Holding } from '../engine/verify';

export const unclearAnswer = 'Shares are not known on this date.';
// A court family whose deaths all stopped: the land can show the first holding only.
export const notWorkedOutAnswer = 'Shares are not worked out.';

export function answerText(rows: Holding[]): string {
  if (rows.length === 0) return 'No recorded owners.';
  const smallest = rows.reduce((a, b) => a.num * b.den <= b.num * a.den ? a : b);
  const owners = rows.length === 1 ? '1 owner' : `${rows.length} owners`;
  return `${owners}. Smallest share ${smallest.num}/${smallest.den}.`;
}

const dateFormat = new Intl.DateTimeFormat('en-US', {
  day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC',
});

export function dateText(iso: string) {
  return dateFormat.format(new Date(`${iso}T00:00:00Z`));
}

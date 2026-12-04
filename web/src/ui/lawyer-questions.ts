const sale = "Ask your lawyer: has any owner listed here sold, given away or renounced a share? This worksheet doesn't read deeds.";
const sign = 'Ask your lawyer: who must sign for each owner listed here?';
const assumptions = 'Ask your lawyer: does each line under "What these shares assume" hold for this family?';

function list(names: readonly string[]): string {
  return names.length > 1 ? `${names.slice(0, -1).join(', ')} and ${names[names.length - 1]}` : names.join('');
}

/** Two or three plain questions to take to a lawyer, built from what the worksheet shows: the
 * owners with facts still missing, whether the shares rest on assumptions, and what the worksheet
 * never reads. Questions only, never advice. */
export function lawyerQuestions({ missingFor, assumes }: { missingFor: readonly string[]; assumes: boolean }): string[] {
  const asked: string[] = [];
  if (missingFor.length) asked.push(`Ask your lawyer: what record would settle the facts still missing for ${list(missingFor)}?`);
  if (assumes) asked.push(assumptions);
  asked.push(sale, sign);
  return asked.slice(0, 3);
}

import { messageSentence } from './to-settle-text';

const listed = new Intl.ListFormat('en-US');
// A name ends the sentence with its own period where it has one ("James Payton, Sr.").
const ended = (text: string) => text.endsWith('.') ? text : `${text}.`;

type Shape = {
  // The engine's sentence for one person: the person first, then the parts every such sentence about
  // the same death shares.
  pattern: RegExp;
  // who: "these 5 people" where the names show how many people there are, or "these people".
  say: (people: string, who: string, shared: readonly string[]) => string;
};

// The engine's reasons that each name one person, word for word as settle.ts and engine.py write
// them. Reasons with the same shared parts say the same thing about different people.
const shapes: Readonly<Record<string, Shape>> = {
  survivorship_unclear: {
    pattern: /^the record does not show whether (.+) outlived (.+): no date places them alive, or dead, on a day after \2's last possible death day$/,
    say: (people, who, [decedent]) => `For each of ${who}, the record does not show whether they outlived ${decedent}: `
      + `${ended(people)} No date places them alive, or dead, on a day after ${decedent}'s last possible death day.`,
  },
  born_after: {
    pattern: /^(.+) was born after (.+) died$/,
    say: (people, who, [decedent]) => `Each of ${who} was born after ${decedent} died: ${ended(people)}`,
  },
  birth_unclear: {
    pattern: /^(.+)'s birth date range overlaps (.+)'s death$/,
    say: (people, who, [decedent]) => `For each of ${who}, the birth date range overlaps ${decedent}'s death: ${ended(people)}`,
  },
  two_lines_of_descent: {
    pattern: /^(.+) descends from (.+) by (\d+) lines$/,
    say: (people, who, [decedent, lines]) => `Each of ${who} descends from ${decedent} by ${lines} lines: ${ended(people)}`,
  },
};

/** The person one of the engine's reasons names, where the reason has one of the shapes above. */
export function reasonPerson(code: string, message: string): string | undefined {
  return shapes[code]?.pattern.exec(message)?.[1];
}

/** One code's reasons as a stop card says them: the reasons that say the same thing about different
 * people as one sentence naming them all, in the engine's order, and every other reason as its own
 * sentence. The engine's reasons name people, never their ids, so a name given twice for one reason
 * stays twice: it may be two people who share a name (two children named Pat Carter), or one person
 * the engine gives a reason per line of descent, and nothing in the record here tells which. Only
 * where every name differs does the sentence say how many people that is. */
export function groupedReasons(code: string, messages: readonly string[]): string[] {
  const shape = shapes[code];
  const groups: { key: string; shared: string[]; people: string[]; message: string }[] = [];
  for (const [index, message] of messages.entries()) {
    const found = shape?.pattern.exec(message);
    const key = found ? JSON.stringify(found.slice(2)) : `unshaped ${index}`;
    const group = found && groups.find((other) => other.key === key);
    if (group) group.people.push(found[1]);
    else groups.push({ key, shared: found ? found.slice(2) : [], people: found ? [found[1]] : [], message });
  }
  return groups.map(({ shared, people, message }) => {
    if (people.length < 2) return messageSentence(message);
    const who = new Set(people).size === people.length ? `these ${people.length} people` : 'these people';
    return shape!.say(listed.format(people), who, shared);
  });
}

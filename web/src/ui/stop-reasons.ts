import { messageSentence } from './to-settle-text';

const listed = new Intl.ListFormat('en-US');
// A name ends the sentence with its own period where it has one ("James Payton, Sr.").
const ended = (text: string) => text.endsWith('.') ? text : `${text}.`;

type Shape = {
  // The engine's sentence for one person: the person first, then the parts every such sentence about
  // the same death shares.
  pattern: RegExp;
  say: (people: string, count: number, shared: readonly string[]) => string;
};

// The engine's reasons that each name one person, word for word as settle.ts and engine.py write
// them. Reasons with the same shared parts say the same thing about different people.
const shapes: Readonly<Record<string, Shape>> = {
  survivorship_unclear: {
    pattern: /^the record does not show whether (.+) outlived (.+): no date places them alive, or dead, on a day after \2's last possible death day$/,
    say: (people, count, [decedent]) => `For each of these ${count} people, the record does not show whether they outlived ${decedent}: `
      + `${ended(people)} No date places them alive, or dead, on a day after ${decedent}'s last possible death day.`,
  },
  born_after: {
    pattern: /^(.+) was born after (.+) died$/,
    say: (people, count, [decedent]) => `Each of these ${count} people was born after ${decedent} died: ${ended(people)}`,
  },
  birth_unclear: {
    pattern: /^(.+)'s birth date range overlaps (.+)'s death$/,
    say: (people, count, [decedent]) => `For each of these ${count} people, the birth date range overlaps ${decedent}'s death: ${ended(people)}`,
  },
  two_lines_of_descent: {
    pattern: /^(.+) descends from (.+) by (\d+) lines$/,
    say: (people, count, [decedent, lines]) => `Each of these ${count} people descends from ${decedent} by ${lines} lines: ${ended(people)}`,
  },
};

/** The person one of the engine's reasons names, where the reason has one of the shapes above. */
export function reasonPerson(code: string, message: string): string | undefined {
  return shapes[code]?.pattern.exec(message)?.[1];
}

/** One code's reasons as a stop card says them: the reasons that say the same thing about different
 * people as one sentence naming them all, in the engine's order, and every other reason as its own
 * sentence. A person the engine names twice for one reason (a descendant reached by two lines gets a
 * reason per line) is named and counted once. */
export function groupedReasons(code: string, messages: readonly string[]): string[] {
  const shape = shapes[code];
  const groups: { key: string; shared: string[]; people: string[]; message: string }[] = [];
  for (const [index, message] of messages.entries()) {
    const found = shape?.pattern.exec(message);
    const key = found ? JSON.stringify(found.slice(2)) : `unshaped ${index}`;
    const group = found && groups.find((other) => other.key === key);
    if (group) {
      if (!group.people.includes(found[1])) group.people.push(found[1]);
    } else groups.push({ key, shared: found ? found.slice(2) : [], people: found ? [found[1]] : [], message });
  }
  return groups.map(({ shared, people, message }) => people.length > 1
    ? shape!.say(listed.format(people), people.length, shared) : messageSentence(message));
}

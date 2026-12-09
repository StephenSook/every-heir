export type CopyOutcome = { kind: 'stale' } | { kind: 'written'; text: string } | { kind: 'refused'; text: string };

// Copy link builds its text first (compressing the family takes a moment), then writes it. Only the
// newest press may write: a press still building or waiting when another press, an edit, a new date
// or the panel closing comes along writes nothing. Writes run one at a time, in order, so an earlier
// write never lands after a later one.
export function linkCopier(write: (text: string) => Promise<void>) {
  let ticket = 0;
  let writes: Promise<unknown> = Promise.resolve();
  return {
    cancel() {
      ticket++;
    },
    async copy(build: () => Promise<string>): Promise<CopyOutcome> {
      const asked = ++ticket;
      let text: string;
      try {
        text = await build();
      } catch (error) {
        if (asked !== ticket) return { kind: 'stale' };
        throw error;
      }
      const done = writes.then(async (): Promise<CopyOutcome> => {
        if (asked !== ticket) return { kind: 'stale' };
        try {
          await write(text);
        } catch {
          // A refusal that comes back after a newer press, an edit or a new date is about an old
          // link, so it offers nothing to copy by hand.
          return asked === ticket ? { kind: 'refused', text } : { kind: 'stale' };
        }
        return asked === ticket ? { kind: 'written', text } : { kind: 'stale' };
      });
      writes = done;
      return done;
    },
  };
}

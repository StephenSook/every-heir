import type { PathLine, PathStep } from '../engine/paths';
import type { Holding } from '../engine/verify';
import { deathDateText, fraction } from './path-text';

export type PlaybackFrame = { description: string; equation?: string; hop?: PathStep };

export function playbackFrames(holding: Holding, lines: PathLine[], names: ReadonlyMap<string, string>): PlaybackFrame[] {
  if (BigInt(lines.length) !== holding.paths || !lines.some(({ steps }) => steps.length)) return [];
  // A partial path cannot explain the holdings row. The worker normally checks this before it answers.
  if (lines.some(({ start, steps }) => (steps.at(-1)?.to ?? start) !== holding.owner
    || steps.some(({ from, death, running, statute, share }, index) =>
      from !== (steps[index - 1]?.to ?? start) || !death?.from || !death.to || !running || !share || !statute?.reading_text))) return [];

  const name = (id: string) => names.get(id) ?? id;
  const frames: PlaybackFrame[] = [{ description: 'Follow the share along each line.' }];
  for (const [lineIndex, { initial, steps }] of lines.entries()) {
    const start = fraction(initial);
    const factors = [start === '1/1' ? '1' : start];
    for (const hop of steps) {
      const { from, to, share, death, running } = hop;
      const passed = fraction(share);
      const part = fraction(running);
      factors.push(passed);
      const year = death.from.slice(0, 4);
      const date = death.from === `${year}-01-01` && death.to === `${year}-12-31` ? `in ${year}` : deathDateText(death);
      frames.push({
        hop,
        description: `Line ${lineIndex + 1}. ${name(from)} died ${date}. ${name(to)} took ${passed} of that share. Running total ${part}.`,
        equation: `${factors.join(' × ')} = ${part}`,
      });
    }
  }
  const total = fraction(holding);
  const parts = lines.map(({ product }) => fraction(product));
  frames.push({
    description: parts.length > 1 ? `${parts.join(' plus ')} equals ${total}.` : `${name(holding.owner)} holds ${total}.`,
    equation: parts.length > 1 ? `${parts.join(' + ')} = ${total}` : total,
  });
  return frames;
}

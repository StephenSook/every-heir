import { useEffect, useLayoutEffect, useState } from 'preact/hooks';
import type { PathLine } from '../engine/paths';
import type { Holding } from '../engine/verify';
import { opinionPage } from './court-families';
import { planRoleWords, type PlaybackFrame, type PlanRole } from './path-playback';
import { ShareDiamond } from './ShareDiamond';

const hopDuration = 900;
const lessMotion = '(prefers-reduced-motion: reduce)';

export function PathPlayback({ holding, lines, names, tract, frames, plan }: {
  holding: Holding; lines: PathLine[]; names: ReadonlyMap<string, string>; tract: string; frames: PlaybackFrame[];
  // Relate's PROFILE plan of the holdings query for this tract and date (path-playback.ts playbackPlan),
  // where the worker read one.
  plan?: { lines: string[]; roles: (PlanRole | undefined)[] };
}) {
  const [position, setPosition] = useState(0);
  const [playing, setPlaying] = useState(false);
  const last = frames.length - 1;
  const frame = frames[Math.min(position, last)];
  const finished = position === last;
  const statutes = new Map(frames.flatMap(({ hop }) => hop ? [[hop.statute.key, hop.statute] as const] : []));
  // The plan row this frame lights, by its operator name, for the live line.
  const lit = plan?.roles.indexOf(frame.role) ?? -1;
  const litText = plan && lit > 0 ? ` Lit plan row: ${plan.lines[lit].trim().split(/\s+/)[0]}, ${planRoleWords[frame.role]}.` : '';

  useLayoutEffect(() => {
    setPosition(0);
    setPlaying(false);
  }, [lines]);

  useEffect(() => {
    if (!playing || position >= last) return;
    const preference = matchMedia(lessMotion);
    const stopForLessMotion = () => { if (preference.matches) setPlaying(false); };
    preference.addEventListener('change', stopForLessMotion);
    const timer = window.setTimeout(() => {
      if (!preference.matches) setPosition(position + 1);
      if (position + 1 === last || preference.matches) setPlaying(false);
    }, hopDuration);
    return () => {
      preference.removeEventListener('change', stopForLessMotion);
      window.clearTimeout(timer);
    };
  }, [last, playing, position]);

  function goTo(step: number) {
    if (step < 0 || step > last || step === position) return;
    setPlaying(false);
    setPosition(step);
  }

  return <div class="path-playback">
    <div class="path-playback-controls">
      <button type="button" onClick={() => {
        if (playing) {
          setPlaying(false);
          return;
        }
        if (matchMedia(lessMotion).matches) {
          goTo(finished ? 1 : position + 1);
          return;
        }
        if (position === 0 || finished) setPosition(1);
        setPlaying(true);
      }}>{playing ? 'Pause' : 'Play'}</button>
      <button type="button" aria-disabled={position === 0} onClick={() => goTo(position - 1)}>Previous step</button>
      <button type="button" aria-disabled={finished} onClick={() => goTo(position + 1)}>Next step</button>
      <button type="button" aria-disabled={position === 0} onClick={() => goTo(0)}>Restart</button>
    </div>
    <p class="visually-hidden" aria-live="polite" aria-atomic="true">{frame.description}{litText}</p>
    <div class="path-playback-frames" aria-hidden="true">
      {frames.map(({ description, equation }, index) => <div key={index} class="path-playback-frame"
        data-inactive={frame !== frames[index] ? '' : undefined}>
        <p>{description}</p>
        {equation && <p class="path-arithmetic"><strong>{equation}</strong></p>}
      </div>)}
    </div>
    <ShareDiamond owner={holding.owner} total={holding} lines={lines} names={names} tract={tract}
      highlight={finished ? 'all' : frame.hop} />
    {/* Right under the drawing, so the lit row is in view while it plays. Each row's counts are for
        every owner of the tract. */}
    {plan && <div class="path-playback-plan" data-playback-plan>
      <p>Relate's PROFILE of this read, all owners of the tract. The lit row, marked &gt;, did this step: the HELD
        lookup, the PASSED_TO walk for a transfer, or the projection that adds the owner's lines for the sum.</p>
      {/* The marker is text, so the lit row still shows where forced colors drop the fill. */}
      <pre tabIndex={0}>{plan.lines.map((line, index) => <span key={index} data-plan-role={plan.roles[index]}
        data-highlighted={index === lit ? '' : undefined} aria-current={index === lit ? 'step' : undefined}>
        <span class="plan-marker" aria-hidden="true">{index === lit ? '> ' : '  '}</span>{line}</span>)}</pre>
    </div>}
    {[...statutes.values()].map(({ key, url, cite, reading_text }) => <div class="path-rule path-playback-rule" key={key}
      data-playback-statute={key} data-highlighted={finished || frame.hop?.statute.key === key ? '' : undefined}>
      <a href={opinionPage(url)} target="_blank" rel="noreferrer">{cite}</a>
      <blockquote cite={url}>{reading_text}</blockquote>
    </div>)}
  </div>;
}

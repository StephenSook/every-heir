import { useLayoutEffect, useRef } from 'preact/hooks';

export type LoaderSteps = { engineBytes?: number; deaths?: number; shares?: number };

export function HonestLoader({ steps, dock, target, done }: {
  steps: LoaderSteps;
  dock: boolean;
  target: HTMLElement;
  done: () => void;
}) {
  const item = useRef<HTMLDivElement>(null);

  useLayoutEffect(() => {
    const loader = item.current;
    if (!dock || !loader) return;
    const reduce = matchMedia('(prefers-reduced-motion: reduce)');
    if (reduce.matches) {
      done();
      return;
    }
    const from = loader.getBoundingClientRect();
    const to = target.getBoundingClientRect();
    const animation = loader.animate([
      { transform: 'none' },
      { transform: `translate(${to.x - from.x}px, ${to.y - from.y}px) scale(${to.width / from.width}, ${to.height / from.height})` },
    ], { duration: 600, easing: 'cubic-bezier(0.76, 0, 0.24, 1)', fill: 'forwards' });
    const finish = () => done();
    reduce.addEventListener('change', finish);
    animation.addEventListener('finish', finish, { once: true });
    return () => {
      reduce.removeEventListener('change', finish);
      animation.removeEventListener('finish', finish);
      animation.cancel();
    };
  }, [dock, target, done]);

  if (steps.engineBytes === undefined) return null;
  return <div class="honest-loader" data-honest-loader="" role="status" ref={item}>
    <span data-loader-step="engine">Engine {(steps.engineBytes / 1_000_000).toFixed(1)} MB</span>
    {steps.deaths !== undefined && <span data-loader-step="replayed">Replayed {steps.deaths} {steps.deaths === 1 ? 'death' : 'deaths'}</span>}
    {steps.shares !== undefined && <span data-loader-step="holdings">Checked {steps.shares} {steps.shares === 1 ? 'share' : 'shares'}</span>}
  </div>;
}

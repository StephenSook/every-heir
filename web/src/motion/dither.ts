export const crackDurationMs = 320;

const cellSize = 4;
const bayer = [
  [0, 8, 2, 10],
  [12, 4, 14, 6],
  [3, 11, 1, 9],
  [15, 7, 13, 5],
];
const levels = 16;

type CrackStrip = { y: number; height: number; splitXs: readonly number[] };
type CrackRun = { x: number; y: number; height: number };

function cellIndex(pixel: number) {
  const cell = Math.floor(pixel / cellSize);
  return ((cell % bayer.length) + bayer.length) % bayer.length;
}

// Coordinates are in canvas CSS pixels. The Bayer grid stays fixed as the
// strip moves, and runs are clipped to the exact bounds of the strip.
export function crackFrame(strip: CrackStrip, elapsedMs: number, reducedMotion: boolean): CrackRun[] {
  const { y, height, splitXs } = strip;
  const step = reducedMotion ? levels : Math.floor(elapsedMs / (crackDurationMs / levels));
  if (step <= 0 || height <= 0) return [];
  if (step >= levels) return splitXs.map((x) => ({ x, y, height }));

  const runs: CrackRun[] = [];
  const bottom = y + height;
  for (const x of splitXs) {
    const column = cellIndex(x);
    let run: CrackRun | undefined;
    for (let top = y; top < bottom;) {
      const end = Math.min(bottom, (Math.floor(top / cellSize) + 1) * cellSize);
      if (bayer[cellIndex(top)][column] < step) {
        if (run) run.height = end - run.y;
        else {
          run = { x, y: top, height: end - top };
          runs.push(run);
        }
      } else {
        run = undefined;
      }
      top = end;
    }
  }
  return runs;
}

// The caller clears the overlay and sets fillStyle before painting a frame.
export function drawCrackFrame(
  context: CanvasRenderingContext2D,
  strip: CrackStrip,
  elapsedMs: number,
  reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches,
) {
  for (const run of crackFrame(strip, elapsedMs, reducedMotion)) {
    context.fillRect(run.x, run.y, 1, run.height);
  }
}

import { expect, test } from 'vitest';
import { crackFrame } from './dither';

const strip = { y: 0, height: 14, splitXs: [0, 4, 8] };
const final = [
  { x: 0, y: 0, height: 14 },
  { x: 4, y: 0, height: 14 },
  { x: 8, y: 0, height: 14 },
];

test('intermediate_frame_differs_from_final', () => {
  expect(crackFrame(strip, 0, false)).toEqual([]);
  expect(crackFrame(strip, 160, false)).toEqual([
    { x: 0, y: 0, height: 4 },
    { x: 0, y: 8, height: 4 },
    { x: 4, y: 4, height: 4 },
    { x: 4, y: 12, height: 2 },
    { x: 8, y: 0, height: 4 },
    { x: 8, y: 8, height: 4 },
  ]);
  expect(crackFrame(strip, 319, false)).toEqual([
    { x: 0, y: 0, height: 12 },
    ...final.slice(1),
  ]);
  expect(crackFrame(strip, 320, false)).toEqual(final);
});

test('reduced_motion_shows_final_at_once', () => {
  expect(crackFrame(strip, 0, true)).toEqual(final);
});

test('partial_cells_stay_inside_the_strip', () => {
  expect(crackFrame({ y: 2, height: 8, splitXs: [8] }, 160, false)).toEqual([
    { x: 8, y: 2, height: 2 },
    { x: 8, y: 8, height: 2 },
  ]);
});

import { expect, test } from 'vitest';
import { flipMotion } from './flip';

const first = { x: 4, y: 10, width: 60, height: 30 };
const last = { x: 24, y: 5, width: 120, height: 60 };

test('inverts_position_and_size_then_uses_the_final_layout', () => {
  expect(flipMotion(first, last, 2, false)).toEqual({
    keyframes: [
      { transformOrigin: 'top left', transform: 'translate(-20px, 5px) scale(0.5, 0.5)' },
      { transformOrigin: 'top left', transform: 'none' },
    ],
    timing: { duration: 600, delay: 80, easing: 'cubic-bezier(0.625, 0.05, 0, 1)', fill: 'backwards' },
  });
});

test('reduced_motion_keeps_the_final_layout_without_animation', () => {
  expect(flipMotion(first, last, 2, true)).toBeUndefined();
});

test('unchanged_or_hidden_destinations_need_no_animation', () => {
  expect(flipMotion(last, last, 0, false)).toBeUndefined();
  expect(flipMotion(first, { ...last, width: 0 }, 0, false)).toBeUndefined();
});

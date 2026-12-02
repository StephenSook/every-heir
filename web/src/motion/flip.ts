type FlipRect = Pick<DOMRectReadOnly, 'x' | 'y' | 'width' | 'height'>;
type FlipMotion = { keyframes: Keyframe[]; timing: KeyframeAnimationOptions };

const active = new WeakMap<Element, Animation>();

export function flipMotion(
  first: FlipRect,
  last: FlipRect,
  index: number,
  reducedMotion: boolean,
): FlipMotion | undefined {
  if (reducedMotion || last.width <= 0 || last.height <= 0) return;

  const x = first.x - last.x;
  const y = first.y - last.y;
  const scaleX = first.width / last.width;
  const scaleY = first.height / last.height;
  if (x === 0 && y === 0 && scaleX === 1 && scaleY === 1) return;

  return {
    keyframes: [
      {
        transformOrigin: 'top left',
        transform: `translate(${x}px, ${y}px) scale(${scaleX}, ${scaleY})`,
      },
      { transformOrigin: 'top left', transform: 'none' },
    ],
    timing: {
      duration: 600,
      delay: 40 * index,
      easing: 'cubic-bezier(0.625, 0.05, 0, 1)',
      fill: 'backwards',
    },
  };
}

// Call after placing the element in its final layout. Cancel the previous
// effect before reading the destination so a second action can run immediately.
export function playFlip(
  element: Element,
  first: FlipRect,
  index = 0,
  reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches,
) {
  active.get(element)?.cancel();
  active.delete(element);
  const motion = flipMotion(first, element.getBoundingClientRect(), index, reducedMotion);
  if (!motion) return;

  const animation = element.animate(motion.keyframes, motion.timing);
  active.set(element, animation);
  return animation;
}

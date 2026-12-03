// Put focus back on an opener a frame after a sheet or form closes, unless focus already went
// somewhere: the browser's own dialog close returns it, and a quick keyboard user may have moved on.
export function restoreFocusLater(target: () => HTMLElement | null | undefined, closed?: () => Element | null | undefined) {
  requestAnimationFrame(() => {
    const active = document.activeElement;
    if (active && active !== document.body && !closed?.()?.contains(active)) return;
    target()?.focus({ preventScroll: true });
  });
}

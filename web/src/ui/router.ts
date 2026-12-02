import { useLayoutEffect, useState } from 'preact/hooks';

export function goTo(hash: string) {
  if (location.hash === hash) return;
  location.hash = hash;
}

export function useRoute() {
  const [hash, setHash] = useState(() => location.hash);
  const [path, query] = hash.slice(1).split('?');
  const view = path === '/check' || path === '/judge' || path === '/worksheet' ? path : '/';

  useLayoutEffect(() => {
    const sync = () => {
      setHash(location.hash);
      window.scrollTo(0, 0);
    };
    window.addEventListener('hashchange', sync);
    return () => window.removeEventListener('hashchange', sync);
  }, []);

  useLayoutEffect(() => {
    if (!hash || new URLSearchParams(query).get('section') === 'under-the-hood') return;
    const main = document.querySelector<HTMLElement>('#land');
    main?.querySelector('h1')?.focus({ preventScroll: true });
    if (matchMedia('(prefers-reduced-motion: reduce)').matches) return;
    const animation = main?.animate([
      { clipPath: 'inset(0 0 4% 0)' },
      { clipPath: 'inset(0 0 0 0)' },
    ], { duration: 450, easing: 'cubic-bezier(0.16, 1, 0.3, 1)' });
    return () => animation?.cancel();
    // A new date or owner stays on the same view.
  }, [view]);

  return { hash, path, params: new URLSearchParams(query), view };
}

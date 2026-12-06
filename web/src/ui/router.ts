import { useLayoutEffect, useState } from 'preact/hooks';

export function goTo(hash: string) {
  if (location.hash === hash) return;
  location.hash = hash;
}

function routeView(path: string) {
  return path === '/check' || path === '/judge' || path === '/worksheet' ? path : '/';
}

export function readRoute(hash: string) {
  const separator = hash.indexOf('?');
  const path = hash.slice(1, separator === -1 ? undefined : separator);
  const query = separator === -1 ? '' : hash.slice(separator + 1);
  return { hash, path, params: new URLSearchParams(query), view: routeView(path) };
}

export function familyRoute(path: '/' | '/worksheet', familyId?: string) {
  return `#${path}${familyId ? `?family=${encodeURIComponent(familyId)}` : ''}`;
}

const viewTitles: Record<string, string> = { '/check': 'Court check', '/judge': 'For judges', '/worksheet': 'Worksheet' };

// The tab title for a view. The land is named by the page on it (a court family's title, or the
// form), which the router doesn't know, so the router gives the land the site name alone.
export function pageTitle(view: string, land?: string) {
  const page = viewTitles[view] ?? land;
  return page ? `${page} · Every Heir` : 'Every Heir';
}

export function startHeaderNavigation() {
  const links = document.querySelectorAll<HTMLAnchorElement>('.site-header nav .land-link');
  function sync() {
    const view = routeView(location.hash.slice(1).split('?')[0]);
    const current = view === '/worksheet' ? '#/' : `#${view}`;
    for (const link of links) {
      if (link.getAttribute('href') === current) link.setAttribute('aria-current', 'page');
      else link.removeAttribute('aria-current');
    }
    document.title = pageTitle(view);
  }
  sync();
  window.addEventListener('hashchange', sync);
}

export function useRoute(manageView = true) {
  const [hash, setHash] = useState(() => location.hash);
  const route = readRoute(hash);
  const { params, view } = route;

  useLayoutEffect(() => {
    // The parent can switch which family is visible during hash dispatch.
    // Pick up that route even if this listener was replaced mid-dispatch.
    setHash(location.hash);
    const sync = () => {
      setHash(location.hash);
      if (manageView) window.scrollTo(0, 0);
    };
    window.addEventListener('hashchange', sync);
    return () => window.removeEventListener('hashchange', sync);
  }, [manageView]);

  useLayoutEffect(() => {
    // A link to a section of the judge page leaves focus and scroll to that section.
    if (!manageView || !hash || ['under-the-hood', 'ask'].includes(params.get('section') ?? '')) return;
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

  return route;
}

import { useEffect, useId, useState } from 'preact/hooks';
import type { Statute } from '../engine/paths';
import { opinionPage } from './court-families';

type SourcePage = { rule: string; quote: string; url: string; printed_page?: string | number };

let fetchedPages: Promise<SourcePage[] | undefined> | undefined;

async function readPages(): Promise<SourcePage[] | undefined> {
  try {
    const url = new URL('source-pages.json', document.baseURI);
    const response = await fetch(url, { cache: 'no-store', redirect: 'error' });
    if (!response.ok) return;
    const pages: unknown = await response.json();
    if (Array.isArray(pages)) return pages;
  } catch {
    // Keep the quote readable if its source page is unavailable.
  }
}

export function StatuteQuote({ statute, fetchSourcePages, newTab = false, clamp = false }: {
  statute: Statute;
  fetchSourcePages: boolean;
  newTab?: boolean;
  clamp?: boolean;
}) {
  const { cite, key, rule, reading_text, text, url } = statute;
  const reading = useId();
  const [expanded, setExpanded] = useState(false);
  const [pages, setPages] = useState<SourcePage[]>();
  useEffect(() => {
    let mounted = true;
    function updateLinks() {
      if (!navigator.onLine) {
        setPages(undefined);
        return;
      }
      // A failed read is forgotten, so the links can come back once the tab is online again.
      if (fetchSourcePages) fetchedPages ??= readPages().then((pages) => {
        if (!pages) fetchedPages = undefined;
        return pages;
      });
      void fetchedPages?.then((pages) => {
        if (mounted && navigator.onLine) setPages(pages);
      });
    }
    updateLinks();
    window.addEventListener('online', updateLinks);
    window.addEventListener('offline', updateLinks);
    return () => {
      mounted = false;
      window.removeEventListener('online', updateLinks);
      window.removeEventListener('offline', updateLinks);
    };
  }, [fetchSourcePages]);
  const sourcePage = pages?.find((page) => page?.rule === rule && `${rule}/${page.quote}` === key
    && typeof page.url === 'string' && /^https:\/\//i.test(page.url));
  return <div class="statute-quote">
    {/* A quote read from a court opinion links its readable page, not the opinion's JSON file. */}
    <a href={opinionPage(url)} target={newTab ? '_blank' : undefined} rel={newTab ? 'noreferrer' : undefined}>{cite}</a>
    {/* A dot between the two links, so they do not read as one. */}
    {sourcePage && <>{' '}<span aria-hidden="true" data-source-separator>·</span>{' '}
      <a href={sourcePage.url} target="_blank" rel="noopener noreferrer">
        {sourcePage.printed_page == null ? 'See the source page' : `See it on page ${sourcePage.printed_page}`}
      </a></>}
    <blockquote id={clamp ? reading : undefined} class={clamp && !expanded ? 'statute-preview' : undefined}
      cite={url} data-quote-key={key} data-quote-rule={rule}>{reading_text}</blockquote>
    {clamp && <button type="button" aria-expanded={expanded} aria-controls={reading} onClick={() => setExpanded(!expanded)}>
      {expanded ? 'Show less' : 'Read the full rule'}
    </button>}
    <details class="statute-scan">
      <summary>Text as scanned</summary>
      <blockquote cite={url} data-scanned-text="">{text}</blockquote>
    </details>
  </div>;
}

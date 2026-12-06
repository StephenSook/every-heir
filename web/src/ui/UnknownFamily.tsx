import { createPortal } from 'preact/compat';
import { useLayoutEffect, useRef } from 'preact/hooks';
import { CommandMenu } from './CommandMenu';
import { courtFamilies, verdictWord } from './court-families';
import { goTo } from './router';

// A #/?family= link that names no court family: no engine loads, and the page lists the nine.
export function UnknownFamily({ id }: { id: string }) {
  const heading = useRef<HTMLHeadingElement>(null);
  useLayoutEffect(() => heading.current?.focus({ preventScroll: true }), []);
  const families = courtFamilies.map(({ title, href, verdict }) => ({ label: title, arrow: true, detail: verdictWord(verdict),
    run: () => goTo(href) }));
  return <article class="record-page unknown-family">
    {createPortal(<CommandMenu families={families} actions={[
      { label: 'Court check', arrow: true, run: () => goTo('#/check') },
      { label: 'For judges', arrow: true, run: () => goTo('#/judge') },
    ]} />, document.querySelector('#command-menu')!)}
    <h1 tabIndex={-1} ref={heading}>No court family named {id}.</h1>
    <p><a class="text-target" href="#/">Back to Reed</a></p>
    <h2>Court families</h2>
    <ul class="unknown-families" role="list">
      {courtFamilies.map(({ title, href, verdict, familyId }) => <li key={familyId}>
        <a href={href}>{title}</a> <span class="record-label">{verdictWord(verdict)}</span>
      </li>)}
    </ul>
  </article>;
}

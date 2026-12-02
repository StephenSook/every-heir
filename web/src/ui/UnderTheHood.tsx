import { useLayoutEffect, useRef } from 'preact/hooks';
import store from '../evidence/store.json';

const rows = [
  ['Embedded WASM', 'Relate replays the family in a worker in this tab.', '@relate/relate-wasm'],
  ['Shared cypher/ files', 'The web worker and the CLI use the same holdings query.', 'cypher/holdings.cypher'],
  [`Ontology: ${store.constraints} constraints`, 'The count comes from the committed store.', 'cypher/store_constraints.cypher'],
  ['Sealed court check', 'The sealed record holds the engine answers from before the court answers were added.', 'results/held-out-sealed.json'],
] as const;

export function UnderTheHood({ reveal = false }: { reveal?: boolean }) {
  const band = useRef<HTMLDetailsElement>(null);
  useLayoutEffect(() => {
    if (!reveal) return;
    const details = band.current!;
    details.open = true;
    details.querySelector('summary')?.focus({ preventScroll: true });
    details.scrollIntoView({ block: 'start' });
  }, [reveal]);

  return <section class="hood" aria-label="Under the hood">
    <details ref={band}>
      <summary>Under the hood</summary>
      <div class="hood-rows">
        {rows.map(([label, description, source]) => <details data-hood-row="" key={label}>
          <summary>{label}</summary>
          <p>{description}</p>
          <code>{source}</code>
        </details>)}
        <p>The tab checks an edit in a separate graph before it replaces the current graph.</p>
      </div>
    </details>
  </section>;
}

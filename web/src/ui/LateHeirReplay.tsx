import { useLayoutEffect, useRef } from 'preact/hooks';
import type { Holding } from '../engine/verify';
import { layoutLandBar } from './land-layout';

export const lateHeirId = 'reed-late-heir';

export function LateHeirReplay({ before, after, names, dismiss, newHeir }: {
  before: Holding[];
  after: Holding[];
  names: ReadonlyMap<string, string>;
  dismiss: () => void;
  newHeir?: string;
}) {
  const outline = useRef<HTMLDivElement>(null);
  const ordered = [...before].sort((a, b) => {
    const difference = b.num * a.den - a.num * b.den;
    return difference < 0n ? -1 : difference > 0n ? 1 : 0;
  });
  const { segments } = layoutLandBar(ordered, 0);
  const columns = segments.map(({ weight }) => `minmax(0, ${weight}fr)`).join(' ');
  useLayoutEffect(() => { outline.current!.style.gridTemplateColumns = columns; }, [columns]);
  const old = new Map(before.map((row) => [row.owner, row]));
  const now = new Map(after.map((row) => [row.owner, row]));
  const changes = [...new Set([...old.keys(), ...now.keys()])].flatMap((owner) => {
    const a = old.get(owner);
    const b = now.get(owner);
    const diff = (b?.num ?? 0n) * (a?.den ?? 1n) - (a?.num ?? 0n) * (b?.den ?? 1n);
    return diff ? [{ owner, a, b, smaller: diff < 0n }] : [];
  });
  const smaller = changes.filter((change) => change.smaller).length;
  const added = newHeir ? now.get(newHeir) : undefined;
  const heirLabel = newHeir === lateHeirId ? 'Example heir' : newHeir ? names.get(newHeir) : undefined;
  const fraction = (row?: Holding) => row ? `${row.num}/${row.den}` : 'None';

  return <section class="replay-change" aria-label="Shares after replay">
    <div class="replay-change-header">
      <div>
        {added && <h2 class="panel-heading">{heirLabel} gets {fraction(added)}</h2>}
        <p>{smaller ? `${smaller} ${smaller === 1 ? 'owner' : 'owners'} got smaller` : 'Shares replayed'}</p>
      </div>
      <button type="button" aria-label="Hide comparison" onClick={dismiss}>Hide</button>
    </div>
    <details>
      <summary>Share changes</summary>
      <table>
        <caption class="visually-hidden">Changes in land shares</caption>
        <thead><tr><th scope="col">Owner</th><th scope="col">Before</th><th scope="col">After</th></tr></thead>
        <tbody>{changes.map(({ owner, a, b }) => <tr key={owner}>
          <th scope="row">{names.get(owner) ?? owner}</th><td>{fraction(a)}</td><td>{fraction(b)}</td>
        </tr>)}</tbody>
      </table>
    </details>
    <div class="replay-outline"><span>Before</span>
      <div ref={outline} class="replay-outline-strip" aria-hidden="true">
        {segments.map((segment) => <span key={segment.kind === 'owner' ? segment.row.owner : segment.kind} />)}
      </div><span>After</span>
    </div>
  </section>;
}

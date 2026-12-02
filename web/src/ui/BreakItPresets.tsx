import type { EditChange } from '../engine/edit-facts';

const presets: { label: string; change: EditChange }[] = [
  { label: 'Own grandfather', change: { kind: 'add_child', child: 'jj-reed', parent: 'jc-reed' } },
  { label: 'Child born before parent', change: {
    kind: 'move_dates', id: 'rachel-norman-reed', born: ['1884-01-01', '1884-01-01'],
  } },
  { label: 'Same person twice', change: { kind: 'add_person', id: 'jj-reed', name: 'J. J. Reed' } },
  { label: "Remove widow's election", change: { kind: 'forget_election', id: 'jj-reed' } },
  { label: 'Marry a parent', change: { kind: 'add_marriage', a: 'jc-reed', b: 'jj-reed' } },
];

export function BreakItPresets({ busy, apply }: { busy: boolean; apply: (changes: EditChange[]) => void }) {
  return <div class="edit-presets">
    {presets.map(({ label, change }) => <button type="button" key={label} aria-disabled={busy}
      onClick={(event) => {
        event.currentTarget.focus();
        if (!busy) apply([change]);
      }}>{label}</button>)}
  </div>;
}

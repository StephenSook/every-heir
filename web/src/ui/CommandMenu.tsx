import { useCallback, useEffect, useRef, useState } from 'preact/hooks';
import { ActionBlock } from './ActionBlock';

export type MenuAction = { label: string; run: () => void; arrow?: boolean };

export function CommandMenu({ family, actions }: { family: MenuAction; actions: MenuAction[] }) {
  const trigger = useRef<HTMLButtonElement>(null);
  const dialog = useRef<HTMLDialogElement>(null);
  const search = useRef<HTMLInputElement>(null);
  const [filter, setFilter] = useState('');
  const [expanded, setExpanded] = useState(false);
  const query = filter.trim().toLowerCase();
  const matches = ({ label }: MenuAction) => label.toLowerCase().includes(query);
  const choices = actions.filter(matches);

  function close() {
    dialog.current?.close();
    setExpanded(false);
    trigger.current?.focus({ preventScroll: true });
  }

  const open = useCallback(() => {
    if (!dialog.current || dialog.current.open) return;
    setFilter('');
    dialog.current.showModal();
    setExpanded(true);
    search.current?.focus();
  }, []);

  useEffect(() => {
    function shortcut(event: KeyboardEvent) {
      if (event.key !== '/' || event.defaultPrevented || event.altKey || event.ctrlKey || event.metaKey) return;
      if (document.querySelector('dialog[open]') || (event.target instanceof HTMLElement
        && (event.target.isContentEditable || event.target.matches('input, textarea, select')))) return;
      event.preventDefault();
      open();
    }
    window.addEventListener('keydown', shortcut);
    return () => window.removeEventListener('keydown', shortcut);
  }, [open]);

  function action({ label, run, arrow }: MenuAction) {
    return <ActionBlock key={label} arrow={arrow} data-menu-action="" onClick={() => { close(); run(); }}>{label}</ActionBlock>;
  }

  return <>
    <button type="button" class="command-trigger" aria-haspopup="dialog" aria-expanded={expanded}
      ref={trigger} onClick={open}>Menu</button>
    <dialog class="command-menu" ref={dialog} aria-label="Menu" onCancel={(event) => {
      event.preventDefault();
      event.stopPropagation();
      close();
    }} onKeyDown={(event) => {
      const frame = event.currentTarget;
      const active = document.activeElement;
      if (event.key === 'Escape') {
        event.preventDefault();
        event.stopPropagation();
        close();
        return;
      }
      const tab = event.key === 'Tab';
      if (!tab && event.key !== 'ArrowDown' && event.key !== 'ArrowUp') return;
      const stops = [...frame.querySelectorAll<HTMLElement>(tab ? 'button, input' : '[data-menu-action]')];
      if (stops.length === 0) return;
      const direction = event.shiftKey && tab || event.key === 'ArrowUp' ? -1 : 1;
      const current = stops.findIndex((stop) => stop === active);
      const next = current < 0 ? (direction === 1 ? 0 : stops.length - 1)
        : (current + direction + stops.length) % stops.length;
      event.preventDefault();
      stops[next].focus();
    }}>
      <div class="command-menu-head">
        <h2>Menu</h2>
        <button type="button" aria-label="Close menu" onClick={close}>Close</button>
      </div>
      <label class="visually-hidden" htmlFor="command-search">Find an action</label>
      <input id="command-search" ref={search} type="search" placeholder="Find an action" value={filter}
        onInput={(event) => setFilter(event.currentTarget.value)} />
      <div class="command-menu-groups">
        {matches(family) && <section><h3>Family</h3>{action(family)}</section>}
        {choices.length > 0 && <section><h3>Actions</h3>{choices.map(action)}</section>}
      </div>
      {!matches(family) && choices.length === 0 && <p>No matches.</p>}
    </dialog>
  </>;
}

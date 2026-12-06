import { useId, useLayoutEffect, useRef, useState } from 'preact/hooks';
import type { MenuAction } from './CommandMenu';

export function CasePicker({ title, families }: { title: string; families: MenuAction[] }) {
  const [open, setOpen] = useState(false);
  const picker = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const list = useRef<HTMLUListElement>(null);
  const listId = useId();

  useLayoutEffect(() => {
    if (!open) return;
    function dismissOutside(event: Event) {
      if (event.target instanceof Node && !picker.current?.contains(event.target)) setOpen(false);
    }
    document.addEventListener('pointerdown', dismissOutside);
    document.addEventListener('focusin', dismissOutside);
    return () => {
      document.removeEventListener('pointerdown', dismissOutside);
      document.removeEventListener('focusin', dismissOutside);
    };
  }, [open]);

  function close() {
    setOpen(false);
    trigger.current?.focus({ preventScroll: true });
  }

  return <div class="case-picker" ref={picker} onKeyDown={(event) => {
    if (!open) return;
    if (event.key === 'Escape') {
      event.preventDefault();
      event.stopPropagation();
      close();
    }
    if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      const choices = [...list.current!.querySelectorAll('button')];
      const active = choices.findIndex((choice) => choice === document.activeElement);
      const next = event.key === 'ArrowDown' ? (active + 1) % choices.length
        : active <= 0 ? choices.length - 1 : active - 1;
      event.preventDefault();
      choices[next]?.focus();
    }
  }}>
    <button type="button" class="case-label case-picker-trigger" ref={trigger}
      aria-expanded={open} aria-controls={listId} onClick={(event) => {
        event.currentTarget.focus({ preventScroll: true });
        setOpen(!open);
      }}>{title}</button>
    <ul class="case-picker-list" id={listId} ref={list} role="list" aria-label="Court families" hidden={!open}>
      {families.map(({ label, detail, current, run }) => <li key={label}>
        <button type="button" aria-current={current || undefined} onClick={() => { close(); run(); }}>
          {label}
          <small>{detail}{current && ' · on screen'}</small>
        </button>
      </li>)}
    </ul>
  </div>;
}

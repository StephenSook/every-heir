import type { JSX } from 'preact';
import { forwardRef } from 'preact/compat';

export const ActionBlock = forwardRef<HTMLButtonElement, JSX.IntrinsicElements['button'] & { arrow?: boolean }>(
  ({ arrow, children, class: className, ...props }, ref) => <button type="button"
    class={`action-block ${className ?? ''}`} {...props} ref={ref}>
    <span>{children}</span>
    {arrow && <span class="action-arrow" aria-hidden="true">→</span>}
  </button>,
);

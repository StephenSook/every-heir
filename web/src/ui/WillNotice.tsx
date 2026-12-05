import './will-notice.css';

// Shares here follow Georgia's rules for a person who died without a will. The site has no will
// check, so a family a person types in carries this notice. The phones show the same words
// (ios Worksheet.swift willNotice, android Screens.kt willNotice); tests/test_web_copy.py pins all three.
export const WILL_NOTICE = "Stop if the person who died signed a will. These shares follow Georgia's rules for a person who died without one. Ask a lawyer.";

// The instruction is bold and the reason after it regular, so the notice stays one line on a
// desktop with wider system fonts (Linux's) too.
const cut = WILL_NOTICE.indexOf('. ') + 1;

export function WillNotice() {
  return <div class="will-notice" role="note" data-will-notice=""><span aria-hidden="true">!</span>{' '}
    <strong>{WILL_NOTICE.slice(0, cut)}</strong>{WILL_NOTICE.slice(cut)}</div>;
}

// What happens to a typed family on the web: it lives in the worker's memory for this tab, no
// request carries it (network.e2e.ts), and only a saved family file keeps it after the tab closes.
// A plain block under its own heading: a labelled section here crashed Firefox under axe.
// For a field that takes a person's name or a place: a browser's enhanced spellcheck can send
// the text to its maker, and autocomplete keeps it for later.
export const privateText = { spellcheck: false, autoCorrect: 'off', autoComplete: 'off' } as const;

export function PrivacyNotice() {
  return <div class="own-privacy" data-privacy-notice>
    <h2>Your family stays on this device</h2>
    <p>Nothing you type is sent anywhere. Every Heir has no account and stores nothing on a server. What you
      type stays in this tab and is gone when you close or reload it, unless you save a family file or print
      the worksheet.</p>
    <details>
      <summary>Why this matters</summary>
      <p>Some buyers look for heirs who don't know they own a share, buy it cheaply, and then ask a court to
        divide or sell the whole property. A list of your family's owners can help them. Keep your family file
        and worksheet private, and share them only with your lawyer.</p>
    </details>
  </div>;
}

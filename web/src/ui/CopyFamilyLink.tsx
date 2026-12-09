import { useEffect, useId, useRef, useState } from 'preact/hooks';
import { ActionBlock } from './ActionBlock';
import { encodeFamilyLink, familyLinkHash, longFamilyLink, type FamilyLinkData } from './family-link';
import { privateText } from './PrivacyNotice';

const anyone = 'Anyone with the link can open this family.';

// Sharing is opt-in. The page builds the link only when Copy link is pressed and puts it on the
// clipboard. The address bar never changes, so a family that was never copied is still gone when
// the tab closes or reloads.
export function CopyFamilyLink({ data, asof, familyId }: { data: FamilyLinkData; asof: string; familyId?: string }) {
  const id = useId();
  const [result, setResult] = useState<{ status: string; manual?: string }>();
  const ticket = useRef(0);
  // A line about an earlier copy goes with an edit or another date: that link holds the old family.
  useEffect(() => {
    ticket.current++;
    setResult(undefined);
  }, [data, asof, familyId]);

  async function copy() {
    const asked = ++ticket.current;
    let href: string;
    try {
      const url = new URL(location.href);
      url.search = '';
      url.hash = familyLinkHash({ token: await encodeFamilyLink(data), asof }, familyId);
      href = url.href;
    } catch (error) {
      if (asked === ticket.current) {
        setResult({ status: error instanceof Error && error.message === longFamilyLink
          ? longFamilyLink : 'This family could not be put in a link.' });
      }
      return;
    }
    try {
      await navigator.clipboard.writeText(href);
      if (asked === ticket.current) setResult({ status: `Link copied. ${anyone}` });
    } catch {
      if (asked === ticket.current) {
        setResult({ status: `The link did not copy. Select it below and copy it. ${anyone}`, manual: href });
      }
    }
  }

  return <div class="family-link-panel">
    <ActionBlock aria-describedby={id} onClick={() => { void copy(); }}>Copy link</ActionBlock>
    <p id={id} role="status">{result?.status ?? `Copy link puts this family into a link. ${anyone}`}</p>
    {result?.manual && <label class="family-link-manual">Family link
      <input type="text" readOnly value={result.manual} {...privateText}
        onFocus={(event) => event.currentTarget.select()} /></label>}
  </div>;
}

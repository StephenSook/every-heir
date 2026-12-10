import { useEffect, useId, useLayoutEffect, useState } from 'preact/hooks';
import { ActionBlock } from './ActionBlock';
import { linkCopier } from './copy-link';
import { encodeFamilyLink, familyLinkHash, FamilyLinkError, type FamilyLinkData } from './family-link';
import { privateText } from './PrivacyNotice';

const anyone = 'Anyone with the link can open this family.';
// One copier for the page, so writes to the clipboard run one at a time and only the newest lands.
const copier = linkCopier(async (text) => navigator.clipboard.writeText(text));

// Sharing is opt-in. The page builds the link only when Copy link is pressed and puts it on the
// clipboard. The address bar never changes, so a family that was never copied is still gone when
// the tab closes or reloads.
export function CopyFamilyLink({ data, asof, familyId }: { data: FamilyLinkData; asof: string; familyId?: string }) {
  const id = useId();
  const [result, setResult] = useState<{ status: string; manual?: string }>();
  // While a press is building its link or the browser is writing it, Copy link waits.
  const [copying, setCopying] = useState(false);
  // An edit or another date drops a copy still on its way, and the line about an earlier copy goes
  // with it: that link holds the old family. So does closing the panel. A layout effect, so it runs
  // before the browser can hand the new panel a press: run after paint, it cancelled a press made the
  // moment Copy link appeared.
  useLayoutEffect(() => {
    copier.cancel();
    setResult(undefined);
  }, [data, asof, familyId]);
  useEffect(() => () => copier.cancel(), []);

  async function copy() {
    if (copying) return;
    setCopying(true);
    try {
      const outcome = await copier.copy(async () => {
        const url = new URL(location.href);
        url.search = '';
        url.hash = familyLinkHash({ token: await encodeFamilyLink(data), asof }, familyId);
        return url.href;
      });
      if (outcome.kind === 'written') setResult({ status: `Link copied. ${anyone}` });
      else if (outcome.kind === 'refused') {
        setResult({ status: `The link did not copy. Select it below and copy it. ${anyone}`, manual: outcome.text });
      }
    } catch (error) {
      setResult({ status: error instanceof FamilyLinkError ? error.message : 'This family could not be put in a link.' });
    } finally {
      setCopying(false);
    }
  }

  return <div class="family-link-panel">
    {/* aria-disabled, not disabled, so the button keeps focus while it waits. */}
    <ActionBlock aria-describedby={id} aria-disabled={copying} onClick={() => { void copy(); }}>Copy link</ActionBlock>
    <p id={id} role="status">{result?.status ?? `Copy link puts this family into a link. ${anyone}`}</p>
    {result?.manual && <label class="family-link-manual">Family link
      <input type="text" readOnly value={result.manual} {...privateText}
        onFocus={(event) => event.currentTarget.select()} /></label>}
  </div>;
}

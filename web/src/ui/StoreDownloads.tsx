import { Fragment } from 'preact';
import { holdingsCommand } from 'virtual:readme-facts';
import store from '../evidence/store.json';
import { downloads } from './download-paths';
import './store-downloads.css';

const [storeFile, queryFile] = downloads;

// The committed store with the SHA-256 data/MANIFEST.sha256 pins (the build refuses a store that
// doesn't match it), the holdings query, and the README's relate line that reads them.
export function StoreDownloads() {
  return <section class="store-downloads" data-store-downloads>
    <h2>Ask the store yourself</h2>
    <p>Download the store and the holdings query, put them in data/ and cypher/, and run the README's relate line with the relate CLI 1.5.0.</p>
    <ul class="store-files">
      <li>
        <a class="text-target" href={storeFile.to} download="every-heir.rl">{storeFile.from}</a>
        <span class="store-sha">SHA-256 <code data-store-sha>{store.sha256}</code></span>
      </li>
      <li><a class="text-target" href={queryFile.to} download="holdings.cypher">{queryFile.from}</a></li>
    </ul>
    {/* Each word stays whole, so the line breaks only at its spaces, never inside --read-only. */}
    <pre class="store-command" data-store-command><code>{holdingsCommand.split(' ').map((word, index) => <Fragment key={index}>
      {index > 0 && ' '}<span>{word}</span></Fragment>)}</code></pre>
  </section>;
}

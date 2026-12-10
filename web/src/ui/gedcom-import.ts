// Everything a GEDCOM import needs, run only when someone picks a file or the sample
// (OwnFamilyForm loadGedcomUi): the reader, its review and the sample file. It is its own chunk, so
// the page doesn't parse it at startup, and the service worker precaches it with the shell.
export { parseGedcom, refusalText } from '../gedcom/parse';
export { GedcomReview } from './GedcomReview';
export { default as sampleGedcom } from '../gedcom/sample/reed-v-norman.ged?raw';

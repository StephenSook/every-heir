// Everything a GEDCOM import needs, fetched only when someone picks a file or the sample
// (OwnFamilyForm loadGedcomUi): the reader, its review and the sample file. size-check.mjs lists
// this chunk as on demand, so the page's own bundle and its offline copy leave it out.
export { parseGedcom, refusalText } from '../gedcom/parse';
export { GedcomReview } from './GedcomReview';
export { default as sampleGedcom } from '../gedcom/sample/reed-v-norman.ged?raw';

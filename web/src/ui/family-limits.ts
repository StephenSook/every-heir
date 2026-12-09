import { firstHolder, type FamilyFileValues } from './family-file';
import { descentSteps, maxDescentSteps } from './own-family-status';

// The most a typed family can hold, however it comes in: typed in the form, opened from a family
// file or a GEDCOM file, or opened from a family link. The form lays a family out and walks its
// lines on the page's main thread, so these keep that quick (family-limits.e2e.ts measures a
// family at the limits). Every way in refuses past them in the same words.
export const familyLimits = { heirs: 100, marriages: 50, childLinks: 200, fileBytes: 128_000 } as const;

export const familySizeRefusal = `A family can have at most ${familyLimits.heirs} heirs, ${familyLimits.marriages} marriages `
  + `and ${familyLimits.childLinks} child links.`;
export const repeatedLinkRefusal = 'This family has the same child link twice.';
export const descentRefusal = 'This family has more lines of descent than the page can follow.';
export const fileSizeRefusal = `This file is larger than ${familyLimits.fileBytes / 1000} KB, the most a family file or `
  + 'GEDCOM file can be.';

// What keeps a family out, in words, or nothing. Links are the complete child links, by person.
export function familyShapeProblem(root: string, heirs: number, marriages: number,
  links: readonly { child: string; parent: string }[]) {
  if (heirs > familyLimits.heirs || marriages > familyLimits.marriages || links.length > familyLimits.childLinks) {
    return familySizeRefusal;
  }
  if (new Set(links.map(({ child, parent }) => JSON.stringify([child, parent]))).size < links.length) return repeatedLinkRefusal;
  if (descentSteps(root, links) > maxDescentSteps) return descentRefusal;
}

// The same, for a family as a file or a link holds it, with heirs by row number.
export function familyValuesProblem({ heirs, marriages, children }: FamilyFileValues) {
  return familyShapeProblem(firstHolder, heirs.length, marriages.length,
    children.map(({ child, parent }) => ({ child: String(child), parent: String(parent) })));
}

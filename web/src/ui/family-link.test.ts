import { createHash } from 'node:crypto';
import { readFileSync } from 'node:fs';
import { gzipSync } from 'node:zlib';
import { expect, test } from 'vitest';
import { firstHolder, openedIds, openFamilyValues, serializeFamilyFile, type FamilyFileValues } from './family-file';
import { decodeFamilyLink, encodeFamilyLink, familyLinkHash, type FamilyLinkData } from './family-link';

test('round-trips a typed family and keeps the date outside the compressed facts', async () => {
  const family: FamilyLinkData = { kind: 'own', values: {
    holder: 'Parent', tract: 'Café tract', share: '1/1', death: '2010-05-01',
    heirs: [{ name: 'Child', evidence: 'alive', day: '2015-01-01' }],
    children: [{ child: 1, parent: 'first-holder', eligible: 'yes' }], marriages: [], electionAnswer: '',
  } };
  const token = await encodeFamilyLink(family);
  expect(token).toMatch(/^v1\.[A-Za-z0-9_-]+$/);
  expect(await decodeFamilyLink(token)).toEqual(family);
  // The date rides in the address beside the token, and the link always opens the land.
  expect(familyLinkHash({ token, asof: '2010-05-01' })).toBe(`#/?share=${token}&shareDate=2010-05-01`);
  expect(familyLinkHash({ token, asof: '2010-05-01' }, 'jones-v-alexander'))
    .toBe(`#/?family=jones-v-alexander&share=${token}&shareDate=2010-05-01`);
});

// The SHA-256 of the Reed export, as the build receipt names it for the page to check.
const reedSha256 = createHash('sha256').update(readFileSync(new URL('../../../data/export/reed-v-norman.json', import.meta.url)))
  .digest('hex');

test('keeps court edits in their original batches', async () => {
  const family: FamilyLinkData = { kind: 'edited', familyId: 'reed-v-norman', exportSha256: reedSha256, edits: [
    [{ kind: 'add_person', id: 'test-child', name: 'Child' },
      { kind: 'add_child', child: 'test-child', parent: 'rachel-norman-reed', eligible: 'yes' }],
    [{ kind: 'move_dates', id: 'test-child', alive_on: '1922-01-01' }],
  ] };
  expect(await decodeFamilyLink(await encodeFamilyLink(family))).toEqual(family);
});

function compressed(text: string) {
  return `v1.${gzipSync(text).toString('base64url')}`;
}

test.each([
  'v2.a',
  'v1.invalid',
  compressed('{"kind":"own","file":"{}"}'),
  compressed(`{"kind":"edited","familyId":"reed-v-norman","exportSha256":"${reedSha256}","edits":[[{"kind":"move_dates","id":"jj-reed","died":false}]]}`),
  // An edited link must name the court record its edits were made on.
  compressed('{"kind":"edited","familyId":"reed-v-norman","edits":[[{"kind":"forget_election","id":"jj-reed"}]]}'),
  compressed('{"kind":"edited","familyId":"reed-v-norman","exportSha256":"abc","edits":[[{"kind":"forget_election","id":"jj-reed"}]]}'),
])('refuses an unsupported or malformed family link (%s)', async (token) => {
  await expect(decodeFamilyLink(token)).rejects.toThrow('This family link could not be opened.');
});

test('refuses oversized links before and during decompression', async () => {
  for (const token of [`v1.${'a'.repeat(16_001)}`, compressed('a'.repeat(128_001))]) {
    await expect(decodeFamilyLink(token)).rejects.toThrow('This family link is too long.');
  }
});

// Test fixtures: shapes a hostile link could take, not families from any record.
function typedFamily(heirCount: number, children: FamilyFileValues['children']): FamilyFileValues {
  return {
    holder: 'Parent', tract: 'Home tract', share: '1/1', death: '2010-05-01',
    heirs: Array.from({ length: heirCount }, (_, index) => ({ name: `Heir ${index + 1}`, evidence: 'died' as const, day: '2009-01-01' })),
    marriages: [], children, electionAnswer: '',
  };
}
const typedToken = (values: FamilyFileValues) => compressed(JSON.stringify({ kind: 'own', file: serializeFamilyFile(values) }));

// Each heir is a child of the two before it, so the lines of descent double with each generation:
// about 10^8 lines in 40 heirs and 78 links, far under the byte limits.
const ladder = typedFamily(40, [
  { child: 1, parent: firstHolder, eligible: 'yes' },
  { child: 2, parent: firstHolder, eligible: 'yes' },
  ...Array.from({ length: 38 }, (_, index) => [
    { child: index + 3, parent: index + 2, eligible: 'yes' as const },
    { child: index + 3, parent: index + 1, eligible: 'yes' as const },
  ]).flat(),
]);

test('refuses a typed family whose lines of descent explode, quickly, on open and on copy', async () => {
  const started = performance.now();
  await expect(decodeFamilyLink(typedToken(ladder)))
    .rejects.toThrow('This family has more lines of descent than a link can hold. Save a family file instead.');
  await expect(encodeFamilyLink({ kind: 'own', values: ladder }))
    .rejects.toThrow('This family has more lines of descent than a link can hold.');
  expect(performance.now() - started).toBeLessThan(1000);
});

test('refuses a repeated child link and a family past the link limits, in words', async () => {
  const repeated = typedFamily(1, [{ child: 1, parent: firstHolder, eligible: 'yes' }, { child: 1, parent: firstHolder, eligible: 'yes' }]);
  await expect(decodeFamilyLink(typedToken(repeated))).rejects.toThrow('This family has the same child link twice.');
  await expect(encodeFamilyLink({ kind: 'own', values: repeated })).rejects.toThrow('This family has the same child link twice.');
  const large = typedFamily(201, []);
  await expect(decodeFamilyLink(typedToken(large))).rejects.toThrow('A family link holds at most 200 heirs');
  await expect(encodeFamilyLink({ kind: 'own', values: large })).rejects.toThrow('A family link holds at most 200 heirs');
});

test('the same typed link opens with the same people ids every time', async () => {
  const family = typedFamily(3, [
    { child: 1, parent: firstHolder, eligible: 'yes' },
    { child: 2, parent: firstHolder, eligible: 'yes' },
    { child: 3, parent: 1, eligible: 'yes' },
  ]);
  const token = await encodeFamilyLink({ kind: 'own', values: family });
  const opened = async () => {
    const decoded = await decodeFamilyLink(token);
    if (decoded.kind !== 'own') throw new Error('Expected a typed family.');
    return openFamilyValues(decoded.values, openedIds());
  };
  const [first, second] = [await opened(), await opened()];
  expect(second).toEqual(first);
  expect(first.heirs.map(({ id }) => id)).toEqual(['opened-0001', 'opened-0002', 'opened-0003']);
  expect(first.children.map(({ child, parent }) => [child, parent]))
    .toEqual([['opened-0001', firstHolder], ['opened-0002', firstHolder], ['opened-0003', 'opened-0001']]);
});

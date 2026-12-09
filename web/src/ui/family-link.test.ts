import { gzipSync } from 'node:zlib';
import { expect, test } from 'vitest';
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

test('keeps court edits in their original batches', async () => {
  const family: FamilyLinkData = { kind: 'edited', familyId: 'reed-v-norman', edits: [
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
  compressed('{"kind":"edited","familyId":"reed-v-norman","edits":[[{"kind":"move_dates","id":"jj-reed","died":false}]]}'),
])('refuses an unsupported or malformed family link (%s)', async (token) => {
  await expect(decodeFamilyLink(token)).rejects.toThrow('This family link could not be opened.');
});

test('refuses oversized links before and during decompression', async () => {
  for (const token of [`v1.${'a'.repeat(16_001)}`, compressed('a'.repeat(128_001))]) {
    await expect(decodeFamilyLink(token)).rejects.toThrow('This family link is too long.');
  }
});

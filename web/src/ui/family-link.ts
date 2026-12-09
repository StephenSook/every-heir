import type { EditChange } from '../engine/edit-facts';
import { isDate, parseFamilyFile, serializeFamilyFile, type FamilyFileValues } from './family-file';
import { familyLimits, familyValuesProblem } from './family-limits';

// A family link holds a typed family, or a court family's edits, in the part of the address after
// #, which the browser never sends to a server. The page builds one only when Copy link is pressed:
// typing and editing never change the address bar.
// An edited court family names the SHA-256 of the export its edits were made on, as the build
// receipt gives it, so its edits replay only on that same record.
export type FamilyLinkData = { kind: 'own'; values: FamilyFileValues }
  | { kind: 'edited'; familyId: string; exportSha256: string; edits: EditChange[][] };
export type FamilyLink = { token: string; asof: string };

const prefix = 'v1.';
const maxLinkLength = 16_000;
// The facts inside a link are no larger than a family file can be.
const maxFamilyBytes = familyLimits.fileBytes;
export const badFamilyLink = 'This family link could not be opened.';
export const longFamilyLink = 'This family link is too long.';
export const otherRecordLink = 'This family link was made on another version of this court record, so its edits '
  + 'are not replayed.';
// An edited link replays each batch in the worker before the land shows, so it holds a bounded number.
const maxEditBatches = 200;

// A refusal with words for the person: the page shows the message as it is.
export class FamilyLinkError extends Error {}


function record(value: unknown): value is Record<string, unknown> {
  return !!value && typeof value === 'object' && !Array.isArray(value);
}

function name(value: unknown): value is string {
  return typeof value === 'string' && value.trim().length > 0 && value.length <= 100 && !/[\r\n]/.test(value);
}

function optionalSpan(value: unknown) {
  return value === undefined || value === null || Array.isArray(value) && value.length === 2 && value.every(isDate);
}

function isEdit(value: unknown): value is EditChange {
  if (!record(value)) return false;
  const { kind, id, child, parent, a, b, eligible, election, sex, spouse_election, born, died, alive_on } = value;
  const dates = optionalSpan(born) && optionalSpan(died) && (alive_on == null || isDate(alive_on));
  switch (kind) {
    case 'add_person':
      return name(id) && name(value.name) && dates && (sex == null || sex === 'F' || sex === 'M')
        && (spouse_election == null || ['none', 'child_part', 'dower'].some((choice) => choice === spouse_election));
    case 'move_dates': return name(id) && dates;
    case 'add_child': return name(child) && name(parent) && eligible === 'yes';
    case 'add_marriage': return name(a) && name(b);
    case 'record_election': return name(id) && (election === 'child_part' || election === 'dower');
    case 'forget_election': return name(id);
    default: return false;
  }
}

export async function encodeFamilyLink(data: FamilyLinkData): Promise<string> {
  // Copy link and opening a link ask what every way in asks (family-limits.ts), so a family that copies opens.
  const problem = data.kind === 'own' ? familyValuesProblem(data.values) : undefined;
  if (problem) throw new FamilyLinkError(problem);
  if (data.kind === 'edited' && data.edits.length > maxEditBatches) throw new FamilyLinkError(longFamilyLink);
  const payload = data.kind === 'own' ? { kind: 'own', file: serializeFamilyFile(data.values) } : data;
  const source = new Blob([JSON.stringify(payload)]);
  if (source.size > maxFamilyBytes) throw new FamilyLinkError(longFamilyLink);
  const stream = source.stream().pipeThrough(new CompressionStream('gzip'));
  const compressed = new Uint8Array(await new Response(stream).arrayBuffer());
  const token = prefix + btoa(Array.from(compressed, (byte) => String.fromCharCode(byte)).join(''))
    .replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
  if (token.length > maxLinkLength) throw new FamilyLinkError(longFamilyLink);
  return token;
}

async function readFamilyBytes(token: string) {
  const binary = atob(token.replace(/-/g, '+').replace(/_/g, '/'));
  const source = new Blob([Uint8Array.from(binary, (char) => char.charCodeAt(0))]);
  const reader = source.stream().pipeThrough(new DecompressionStream('gzip')).getReader();
  const decoder = new TextDecoder('utf-8', { fatal: true });
  let size = 0;
  let text = '';
  for (;;) {
    const { done, value } = await reader.read();
    if (done) return text + decoder.decode();
    size += value.byteLength;
    if (size > maxFamilyBytes) {
      await reader.cancel();
      throw new FamilyLinkError(longFamilyLink);
    }
    text += decoder.decode(value, { stream: true });
  }
}

export async function decodeFamilyLink(token: string): Promise<FamilyLinkData> {
  if (token.length > maxLinkLength) throw new FamilyLinkError(longFamilyLink);
  if (!token.startsWith(prefix) || !/^[A-Za-z0-9_-]+$/.test(token.slice(prefix.length))) {
    throw new FamilyLinkError(badFamilyLink);
  }
  try {
    const payload: unknown = JSON.parse(await readFamilyBytes(token.slice(prefix.length)));
    if (record(payload)) {
      if (payload.kind === 'own' && typeof payload.file === 'string') {
        const values = parseFamilyFile(payload.file);
        const problem = familyValuesProblem(values);
        if (problem) throw new FamilyLinkError(problem);
        return { kind: 'own', values };
      }
      const { familyId, exportSha256, edits } = payload;
      if (payload.kind === 'edited' && name(familyId) && typeof exportSha256 === 'string' && /^[0-9a-f]{64}$/.test(exportSha256)
        && Array.isArray(edits) && edits.length && edits.length <= maxEditBatches
        && edits.every((batch): batch is EditChange[] => Array.isArray(batch) && !!batch.length && batch.every(isEdit))) {
        return { kind: 'edited', familyId, exportSha256, edits };
      }
    }
  } catch (error) {
    if (error instanceof FamilyLinkError) throw error;
  }
  throw new FamilyLinkError(badFamilyLink);
}

// The land's address for a copied link: the court family it opens on (none for Reed), the family
// and the date on screen when it was copied.
export function familyLinkHash(link: FamilyLink, familyId?: string) {
  const params = new URLSearchParams();
  if (familyId) params.set('family', familyId);
  params.set('share', link.token);
  params.set('shareDate', link.asof);
  return `#/?${params}`;
}

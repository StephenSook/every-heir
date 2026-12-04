import { isWasmTrap as soundsLikeTrap } from '@relate/relate-wasm/trap.js';

// An error about the family's data or the store's answer, thrown by this app's own code. Its
// message can carry ids and Relate's words, and an id like "unreachable" would read as a trap.
export class DataError extends Error {}

// Whether the WebAssembly instance trapped and must be replaced. The bundle's helper matches trap
// words in any Error's message, so an error this app threw about its data is ruled out first.
export function isWasmTrap(error: unknown): boolean {
  return !(error instanceof DataError) && soundsLikeTrap(error);
}

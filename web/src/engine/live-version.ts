import { signal } from '@preact/signals';

// The Relate version the engine in this tab reported when it started (engine_version.cypher).
export const liveRelateVersion = signal<string | undefined>(undefined);

// The e2e servers use three ports from E2E_PORT (default 4173): Vite preview, a plain static server
// at the root, and a static server under /every-heir/. Another checkout can run the suite at the same
// time with, for example, E2E_PORT=4273.
export const basePort = Number(process.env.E2E_PORT ?? 4173);
if (!Number.isInteger(basePort) || basePort < 1024 || basePort > 65533) {
  throw new Error('E2E_PORT must be a whole number from 1024 to 65533.');
}

export function origin(offset: 0 | 1 | 2) {
  return `http://127.0.0.1:${basePort + offset}`;
}

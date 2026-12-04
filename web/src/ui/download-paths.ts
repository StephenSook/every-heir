// The files the court check offers for the relate CLI: each committed file and where the build
// serves it, beside the page. web/plugins/build-json.ts copies them, so the links and the copies
// share this one list.
export const downloads = [
  { from: 'data/every-heir.rl', to: 'downloads/every-heir.rl' },
  { from: 'cypher/holdings.cypher', to: 'downloads/holdings.cypher' },
] as const;

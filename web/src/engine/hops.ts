// The land's comparison follows each share through one death instead of every death: the same
// holdings.cypher with its path quantifier cut from {0,30} to {0,1}, and nothing else changed.
export const everyHop = '-[:PASSED_TO]->{0,30}';
export const oneHop = '-[:PASSED_TO]->{0,1}';

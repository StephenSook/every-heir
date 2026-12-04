// Each path behind holdings on $as_of, step by step, along typed links only: the original
// holding (HELD), then each PASSED_TO on the path with its share, the rule and quote it cites,
// and the death range it records. The page builds an owner's path lines from these rows, with
// each rule's title and source file SHA-256 read once from path_citations.cypher, and the quote
// text from the family's export (from the store for an edited or typed-in family). It checks the
// lines against owner_paths.cypher and holdings.cypher. Pass null for $owner to read every
// owner's paths.
MATCH (:Tract {id: $tract})<-[h:HELD]-(g:Person)
MATCH p = (g)-[:PASSED_TO]->{0,30}(o:Person)
WHERE ($owner IS NULL OR o.id = $owner)
  AND all(e IN relationships(p) WHERE e.died_to <= date($as_of))
  AND NOT EXISTS { MATCH (o)-[e2:PASSED_TO]->() WHERE e2.died_to <= date($as_of) }
RETURN o.id AS owner, g.id AS start, h.num AS held_num, h.den AS held_den,
       [n IN nodes(p) | n.id] AS ids,
       [n IN nodes(p) | coalesce(n.name, n.id)] AS path,
       [e IN relationships(p) | {num: e.num, den: e.den, rule: e.rule, quote: e.quote,
         died_from: e.died_from, died_to: e.died_to}] AS steps
ORDER BY owner, length(p), [n IN nodes(p) | n.id]

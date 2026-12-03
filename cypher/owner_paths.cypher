// Each path behind holdings on $as_of. Pass null for $owner to read every owner's paths.
MATCH (:Tract {id: $tract})<-[:HELD]-(g:Person)
MATCH p = (g)-[:PASSED_TO]->{0,30}(o:Person)
WHERE ($owner IS NULL OR o.id = $owner)
  AND all(e IN relationships(p) WHERE e.died_to <= date($as_of))
  AND NOT EXISTS { MATCH (o)-[e2:PASSED_TO]->() WHERE e2.died_to <= date($as_of) }
RETURN o.id AS owner, [n IN nodes(p) | coalesce(n.name, n.id)] AS path
ORDER BY owner, length(p), [n IN nodes(p) | n.id]

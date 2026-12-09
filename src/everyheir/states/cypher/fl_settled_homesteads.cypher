// A newly connected tract can reach a death already replayed on another tract.
// Check all such downstream deaths before committing the new shares.
MATCH (origin:Person {id: $person}), (d:Person)-[:SETTLED_UNDER]->(:Rule),
      (g:Person)-[:HELD]->(t:Tract)
WHERE EXISTS { MATCH ANY SHORTEST (origin)-[:PASSED_TO]->{1,30}(d) }
  AND (d = g OR EXISTS { MATCH ANY SHORTEST (g)-[:PASSED_TO]->{1,30}(d) })
  AND NOT (d.id IN t.homestead_no)
RETURN DISTINCT d.id AS person, t.id AS tract, t.homestead_yes AS yes, t.homestead_no AS no
ORDER BY person, tract

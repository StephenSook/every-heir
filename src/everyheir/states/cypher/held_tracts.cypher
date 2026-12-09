// Each state graph contains only that state's land and passing shares.
MATCH (d:Person {id: $person}), (g:Person)-[:HELD]->(t:Tract)
WHERE d = g OR EXISTS { MATCH ANY SHORTEST (g)-[:PASSED_TO]->{1,30}(d) }
RETURN DISTINCT t.id AS tract, t.homestead_yes AS yes, t.homestead_no AS no
ORDER BY tract

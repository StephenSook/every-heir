// Each pair runs from a possible descendant to a possible ancestor.
UNWIND $pairs AS pair
MATCH (d:Person {id: pair[0]}), (a:Person {id: pair[1]})
MATCH p = ANY SHORTEST (d)-[:CHILD_OF]->{1,30}(a)
RETURN [n IN nodes(p) | n.id] AS ids
ORDER BY length(p), d.id LIMIT 1

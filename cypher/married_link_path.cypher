// Find the two recorded parts of the spouses' line. The proposed link joins them.
MATCH (c:Person {id: $child}), (p:Person {id: $parent}), (d:Person)-[:MARRIED]-(a:Person)
MATCH lower = ANY SHORTEST (d)-[:CHILD_OF]->{0,30}(c)
MATCH upper = ANY SHORTEST (p)-[:CHILD_OF]->{0,30}(a)
RETURN [n IN nodes(lower) | n.id] + [n IN nodes(upper) | n.id] AS ids
ORDER BY length(lower) + length(upper), d.id, a.id LIMIT 1

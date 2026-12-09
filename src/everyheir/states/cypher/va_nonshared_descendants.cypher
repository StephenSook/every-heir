// Section 64.2-200(A)(1) also counts descendants behind a living parent.
MATCH (d:Person {id: $decedent}), (s:Person {id: $spouse}), (k:Person)
WHERE EXISTS { MATCH ANY SHORTEST (k)-[:CHILD_OF]->{1,30}(d) }
  AND NOT EXISTS { MATCH ANY SHORTEST (k)-[:CHILD_OF]->{1,30}(s) }
  AND (k.died_to IS NULL OR k.died_to >= d.died_from)
RETURN s.descendants_complete AS spouse_complete, k.born_to AS born_to,
       k.alive_on AS alive_on, k.died_from AS died_from

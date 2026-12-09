// Section 732.102 counts descendants even when their living parent would inherit.
MATCH (d:Person {id: $decedent}), (s:Person {id: $spouse}), (k:Person)
WITH d, s, k,
     EXISTS { MATCH ANY SHORTEST (k)-[:CHILD_OF]->{1,30}(d) } AS of_decedent,
     EXISTS { MATCH ANY SHORTEST (k)-[:CHILD_OF]->{1,30}(s) } AS of_spouse
WHERE of_decedent OR of_spouse
RETURN k.id AS id, of_decedent, of_spouse, s.descendants_complete AS spouse_complete,
       d.descendants_complete AS decedent_complete,
       k.born_from AS born_from, k.born_to AS born_to, k.died_to AS died_to,
       k.alive_on AS alive_on, k.died_from AS died_from
ORDER BY id

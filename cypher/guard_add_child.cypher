// Checks before (child)-[:CHILD_OF]->(parent) is written.
MATCH (c:Person {id: $child}), (p:Person {id: $parent})
RETURN
  c.id = p.id OR EXISTS { MATCH ANY SHORTEST (p)-[:CHILD_OF]->+(c) } AS cycle,
  c.born_to IS NOT NULL AND p.born_from IS NOT NULL AND c.born_to < p.born_from
    AS born_before_parent,
  EXISTS { MATCH (c)-[:CHILD_OF]->(p) } AS already_linked

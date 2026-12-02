// Checks before (child)-[:CHILD_OF]->(parent) is written. The loop check follows 30
// generations, as far as the descendant reads; a longer loop is refused when a death in it is
// settled (descent_too_deep).
MATCH (c:Person {id: $child}), (p:Person {id: $parent})
RETURN
  c.id = p.id OR EXISTS { MATCH ANY SHORTEST (p)-[:CHILD_OF]->{1,30}(c) } AS cycle,
  c.born_to IS NOT NULL AND p.born_from IS NOT NULL AND c.born_to < p.born_from
    AS born_before_parent,
  EXISTS { MATCH (c)-[:CHILD_OF]->(p) } AS already_linked,
  // The link puts the child and their descendants in one line with the parent and the
  // parent's ancestors. If any such pair is married, one person would inherit twice.
  EXISTS {
    MATCH (d:Person)-[:MARRIED]-(u:Person)
    WHERE (d = c OR EXISTS { MATCH ANY SHORTEST (d)-[:CHILD_OF]->{1,30}(c) })
      AND (u = p OR EXISTS { MATCH ANY SHORTEST (p)-[:CHILD_OF]->{1,30}(u) })
  } AS married_in_line

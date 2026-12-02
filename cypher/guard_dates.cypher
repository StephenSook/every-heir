// Checks before a person's dates change: each child-parent link they are part of must still
// put the child's birth no earlier than the parent's, and the simultaneous deaths they are
// part of are returned so the order of those deaths can be checked again.
MATCH (p:Person {id: $id})
WITH p, date($born_from) AS born_from, date($born_to) AS born_to
RETURN
  EXISTS { MATCH (p)-[:CHILD_OF]->(q:Person)
           WHERE born_to IS NOT NULL AND q.born_from IS NOT NULL AND born_to < q.born_from }
  OR EXISTS { MATCH (c:Person)-[:CHILD_OF]->(p)
              WHERE c.born_to IS NOT NULL AND born_from IS NOT NULL AND c.born_to < born_from }
    AS born_before_parent,
  COLLECT { MATCH (p)-[:DIED_WITH]-(o:Person)
            RETURN {id: o.id, died_from: o.died_from, died_to: o.died_to,
                    alive_on: o.alive_on} } AS together

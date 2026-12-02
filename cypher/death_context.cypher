// The decedent, whether they were settled already, and every rule era their death range touches.
MATCH (x:Person {id: $x})
OPTIONAL MATCH (r:Rule)
  WHERE x.died_from IS NOT NULL AND r.start <= x.died_to
    AND (r.end_before IS NULL OR x.died_from < r.end_before)
WITH x, collect(r {.id, .title, .start, .end_before, .verified, .problems, .spouse_mode,
                   .floor_num, .floor_den, .requires_election, .applies_to,
                   .descendants}) AS eras
RETURN x.id AS id, x.name AS name, x.died_from AS died_from, x.died_to AS died_to,
       x.spouse_election AS election,
       EXISTS { MATCH (x)-[:PASSED_TO]->() } OR EXISTS { MATCH (x)-[:SETTLED_UNDER]->() }
         AS settled,
       eras

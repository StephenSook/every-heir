// Every descendant who could take a share, at most 30 generations down (settle refuses a
// deeper family first, descent_over_bound.cypher): reached from the decedent through people who all
// died before the decedent did, or died with no evidence of order (a simultaneous death). One row per path, so a person reached two ways shows twice.
MATCH (x:Person {id: $x})
MATCH p = (x)<-[:CHILD_OF]-{1,30}(d:Person)
WHERE all(k IN nodes(p)[1..-1] WHERE (k.died_to IS NOT NULL AND k.died_to < x.died_from)
  OR EXISTS { (k)-[:DIED_WITH]-(x) })
RETURN d.id AS id, d.name AS name, nodes(p)[-2].id AS parent, length(p) AS depth,
  CASE
    // A death before the decedent's places a person whatever the birth range says, since a
    // birth comes before its own death. A day seen alive doesn't: it can contradict the family
    // in too many ways to prove the birth came first.
    WHEN d.died_to IS NOT NULL AND d.died_to < x.died_from THEN 'predeceased'
    WHEN d.born_from IS NOT NULL AND d.born_from > x.died_to THEN 'born_after'
    WHEN d.born_to IS NOT NULL AND d.born_to >= x.died_from THEN 'birth_unclear'
    WHEN d.died_from IS NOT NULL AND d.died_from > x.died_to THEN 'survives'
    WHEN d.alive_on IS NOT NULL AND d.alive_on > x.died_to THEN 'survives'
    WHEN EXISTS { (d)-[:DIED_WITH]-(x) } THEN 'simultaneous'
    ELSE 'unclear'
  END AS status,
  d.born_from IS NULL AS birth_unrecorded
ORDER BY depth, id, parent

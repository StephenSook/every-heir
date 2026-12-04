// Every descendant of the decedent, once each, for the equal-split baseline. Unlike the legal
// read (descendants.cypher), this walks through living people too: the baseline splits among
// every living descendant, whoever their parent is, at most 30 generations down. The status rules match descendants.cypher.
MATCH (x:Person {id: $x})
MATCH (x)<-[:CHILD_OF]-{1,30}(d:Person)
WITH DISTINCT x, d
RETURN d.id AS id, d.name AS name,
  CASE
    WHEN d.died_to IS NOT NULL AND d.died_to < x.died_from THEN 'predeceased'
    WHEN d.born_from IS NOT NULL AND d.born_from > x.died_to THEN 'born_after'
    // A day alive before the death shows the birth came first, unless that day is before the
    // earliest possible birth, which contradicts the birth range and shows nothing.
    WHEN d.born_to IS NOT NULL AND d.born_to >= x.died_from
         AND (d.alive_on IS NULL OR d.alive_on >= x.died_from
              OR (d.born_from IS NOT NULL AND d.alive_on < d.born_from)) THEN 'birth_unclear'
    WHEN d.died_from IS NOT NULL AND d.died_from > x.died_to THEN 'survives'
    WHEN d.alive_on IS NOT NULL AND d.alive_on > x.died_to THEN 'survives'
    WHEN EXISTS { (d)-[:DIED_WITH]-(x) } THEN 'simultaneous'
    ELSE 'unclear'
  END AS status
ORDER BY id

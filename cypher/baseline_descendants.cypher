// Every descendant of the decedent, once each, for the equal-split baseline. Unlike the legal
// read (descendants.cypher), this walks through living people too: the baseline splits among
// every living descendant, whoever their parent is. The status rules match descendants.cypher.
MATCH (x:Person {id: $x})
MATCH (x)<-[:CHILD_OF]-+(d:Person)
WITH DISTINCT x, d
RETURN d.id AS id, d.name AS name,
  CASE
    WHEN d.born_from IS NOT NULL AND d.born_from > x.died_to THEN 'born_after'
    WHEN d.born_to IS NOT NULL AND d.born_to >= x.died_from THEN 'birth_unclear'
    WHEN d.died_to IS NOT NULL AND d.died_to < x.died_from THEN 'predeceased'
    WHEN d.died_from IS NOT NULL AND d.died_from > x.died_to + duration({days: 5})
      THEN 'survives'
    WHEN d.died_from IS NULL AND d.alive_on IS NOT NULL
         AND d.alive_on > x.died_to + duration({days: 5})
      THEN 'survives'
    ELSE 'unclear'
  END AS status
ORDER BY id

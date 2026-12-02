// Each spouse of the decedent, and whether they survived by more than 120 hours.
MATCH (x:Person {id: $x})-[:MARRIED]-(s:Person)
RETURN s.id AS id, s.name AS name, s.sex AS sex,
  CASE
    WHEN s.died_to IS NOT NULL AND s.died_to < x.died_from THEN 'predeceased'
    WHEN s.died_from IS NOT NULL AND s.died_from > x.died_to + duration({days: 5})
      THEN 'survives'
    WHEN s.died_from IS NULL AND s.alive_on IS NOT NULL
         AND s.alive_on > x.died_to + duration({days: 5})
      THEN 'survives'
    ELSE 'unclear'
  END AS status
ORDER BY id

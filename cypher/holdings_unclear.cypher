// People in a tract's chain whose death date range contains $as_of. On that date it is not
// known whether their share had passed yet.
MATCH (t:Tract {id: $tract})<-[:HELD]-(g:Person)
MATCH (g)-[:PASSED_TO]->{0,}(o:Person)
WHERE o.died_from IS NOT NULL AND o.died_from <= $as_of AND $as_of < o.died_to
RETURN DISTINCT o.id AS id, o.name AS name
ORDER BY id

// Every rule era that divided an estate in the store: how many tracts its deaths sit on and how
// many deaths it settled. On data/court-families.rl it answers across all nine court families
// at once, since each family's land is its own tract. On data/every-heir.rl, for Reed's alone.
MATCH (t:Tract)<-[:HELD]-(g:Person)
MATCH (g)-[:PASSED_TO]->{0,30}(d:Person)-[:SETTLED_UNDER]->(r:Rule)
WITH r, count(DISTINCT t) AS tracts, count(DISTINCT d) AS deaths
RETURN r.id AS era, r.title AS title, tracts, deaths
ORDER BY r.start, era

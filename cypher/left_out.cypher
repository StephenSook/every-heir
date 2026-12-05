// One row per relative who received no share at this death.
MATCH (x:Person {id: $x})-[:SETTLED_UNDER]->(era:Rule)
WITH x, era,
  COLLECT { MATCH (x)-[:PASSED_TO]->(h:Person) RETURN DISTINCT h ORDER BY h.id } AS heirs,
  COLLECT { MATCH (r:SurvivorshipRule)-[:STATED_BY]->(:Quote)
            WHERE r.start <= x.died_from AND (r.end_before IS NULL OR x.died_to < r.end_before)
            RETURN coalesce(r.cite, r.title, r.id) } AS rules
WITH *, [h IN heirs WHERE EXISTS { MATCH ANY SHORTEST (h)-[:CHILD_OF]->{1,30}(x) }] AS line_heirs
WITH *, size(heirs) > 0 AND all(h IN heirs WHERE h IN line_heirs OR
  EXISTS { MATCH (x)-[:MARRIED]-(h) }) AS spouse_or_descendants_took
MATCH (p:Person)
// Someone known to be born after the death was no relative at it.
WHERE p <> x AND NOT (p IN heirs) AND (p.born_from IS NULL OR p.born_from <= x.died_to)
WITH *,
  EXISTS { MATCH (x)-[:MARRIED]-(p) } AS spouse,
  EXISTS { MATCH ANY SHORTEST (p)-[:CHILD_OF]->{1,30}(x) } AS descendant,
  EXISTS { MATCH (x)-[:CHILD_OF]->(p) } OR
    EXISTS { MATCH (x)-[:CHILD_OF]->(:Person)<-[:CHILD_OF]-(p) } AS parent_or_sibling
WHERE spouse OR descendant OR parent_or_sibling
WITH *,
  // A spouse can also be an ancestor of p. Only an heir in x's descent line took that line.
  [h IN line_heirs WHERE EXISTS { MATCH ANY SHORTEST (p)-[:CHILD_OF]->{1,30}(h) }
                     AND (h.died_from > x.died_to OR h.alive_on > x.died_to)][0] AS closer
WITH p, heirs, rules, closer,
  CASE
    WHEN p.died_to < x.died_from THEN 'died_before'
    WHEN EXISTS { MATCH (p)-[:DIED_WITH]-(x) } AND size(rules) = 1
      // Settle checks a descendant if at least one line reaches them through earlier deaths,
      // and a parent or sibling when no spouse or descendant took.
      AND (spouse OR (parent_or_sibling AND NOT spouse_or_descendants_took) OR EXISTS {
        MATCH ANY SHORTEST (p)(()-[:CHILD_OF]->(a)
          WHERE a = x OR a.died_to < x.died_from OR EXISTS { MATCH (a)-[:DIED_WITH]-(x) }
        ){1,30}(x)
      }) THEN 'treated_as_died_before'
    WHEN spouse AND era.requires_election AND x.spouse_election = 'dower' THEN 'took_dower'
    WHEN spouse AND era.requires_election AND x.spouse_election = 'none' THEN 'no_election'
    WHEN descendant AND closer IS NOT NULL THEN 'line_taken_by_closer'
    WHEN parent_or_sibling AND spouse_or_descendants_took THEN 'outside_the_line_that_took'
    ELSE 'unexplained'
  END AS reason
RETURN p.id AS person, p.name AS name, reason,
  CASE reason
    WHEN 'died_before' THEN [CASE WHEN p.died_from = p.died_to THEN toString(p.died_to)
      ELSE toString(p.died_from) + ' to ' + toString(p.died_to) END]
    WHEN 'treated_as_died_before' THEN rules
    WHEN 'line_taken_by_closer' THEN [CASE WHEN coalesce(closer.name, '') = '' THEN closer.id
      ELSE closer.name END]
    WHEN 'outside_the_line_that_took' THEN
      [h IN heirs | CASE WHEN coalesce(h.name, '') = '' THEN h.id ELSE h.name END]
    ELSE []
  END AS details
ORDER BY person

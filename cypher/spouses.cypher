// Each spouse of the decedent, and whether the record shows they outlived the decedent:
// alive, or dead, on a day after the decedent's last possible death day. No margin: Georgia's
// 120-hour clause is about a posthumous child surviving birth, not one death after another.
// A spouse whose earliest birth day falls after the decedent's last possible death day is
// born_after, the rule descendants.cypher applies to children: they can't have been married then.
MATCH (x:Person {id: $x})-[:MARRIED]-(s:Person)
RETURN s.id AS id, s.name AS name, s.sex AS sex, s.born_from AS born_from, s.born_to AS born_to,
  CASE
    WHEN s.born_from IS NOT NULL AND s.born_from > x.died_to THEN 'born_after'
    WHEN s.died_to IS NOT NULL AND s.died_to < x.died_from THEN 'predeceased'
    WHEN s.died_from IS NOT NULL AND s.died_from > x.died_to THEN 'survives'
    WHEN s.alive_on IS NOT NULL AND s.alive_on > x.died_to THEN 'survives'
    WHEN EXISTS { (s)-[:DIED_WITH]-(x) } THEN 'simultaneous'
    ELSE 'unclear'
  END AS status
ORDER BY id

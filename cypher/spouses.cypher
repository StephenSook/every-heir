// Each spouse of the decedent, and whether the record shows they outlived the decedent:
// alive, or dead, on a day after the decedent's last possible death day. No margin: Georgia's
// 120-hour clause is about a posthumous child surviving birth, not one death after another.
MATCH (x:Person {id: $x})-[:MARRIED]-(s:Person)
RETURN s.id AS id, s.name AS name, s.sex AS sex,
  CASE
    WHEN s.died_to IS NOT NULL AND s.died_to < x.died_from THEN 'predeceased'
    WHEN s.died_from IS NOT NULL AND s.died_from > x.died_to THEN 'survives'
    WHEN s.alive_on IS NOT NULL AND s.alive_on > x.died_to THEN 'survives'
    WHEN EXISTS { (s)-[:DIED_WITH]-(x) } THEN 'simultaneous'
    ELSE 'unclear'
  END AS status
ORDER BY id

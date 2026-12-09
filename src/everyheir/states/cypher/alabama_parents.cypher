MATCH (:Person {id: $person})-[:CHILD_OF]->(p:Person)
RETURN p.name AS name, p.died_to AS died_to, p.died_from AS died_from, p.alive_on AS alive_on
ORDER BY p.id

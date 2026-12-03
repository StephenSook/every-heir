// People whose order of death with this person is unknown.
MATCH (:Person {id: $x})-[:DIED_WITH]-(p:Person)
RETURN DISTINCT p.id AS id ORDER BY id

MERGE (t:Tract {id: $tract})
  ON CREATE SET t.name = $tract_name
WITH t
MATCH (p:Person {id: $person})
CREATE (p)-[:HELD {num: $num, den: $den}]->(t)

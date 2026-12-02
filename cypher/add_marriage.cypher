// A marriage that still existed when either spouse died.
MATCH (a:Person {id: $a}), (b:Person {id: $b})
CREATE (a)-[:MARRIED]->(b)

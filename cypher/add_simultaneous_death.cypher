// The opinion's evidence that the order of two deaths cannot be known.
MATCH (p:Person {id: $a}), (q:Person {id: $b})
CREATE (p)-[:DIED_WITH]->(q)

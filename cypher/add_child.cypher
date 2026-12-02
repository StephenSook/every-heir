MATCH (c:Person {id: $child}), (p:Person {id: $parent})
CREATE (c)-[:CHILD_OF]->(p)

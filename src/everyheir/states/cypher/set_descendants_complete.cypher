MATCH (p:Person {id: $person})
SET p.descendants_complete = $complete

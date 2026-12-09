MATCH (p:Person {id: $person})
RETURN p.descendants_complete AS complete

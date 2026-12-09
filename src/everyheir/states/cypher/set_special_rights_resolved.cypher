MATCH (p:Person {id: $person})
SET p.special_rights_resolved = $resolved

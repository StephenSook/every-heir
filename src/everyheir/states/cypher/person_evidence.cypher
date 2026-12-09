MATCH (p:Person {id: $person})
RETURN p.descendants_complete AS complete, p.special_rights_resolved AS special_rights_resolved

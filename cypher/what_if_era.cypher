// Read the named rule's checks without changing the date of death.
MATCH (r:Rule {id: $id})
RETURN r.id AS id, r.verified AS verified, r.person_checked AS person_checked

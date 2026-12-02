// Forget a person's recorded spouse election, an edit a client offers. A person never entered
// is left alone.
MATCH (p:Person {id: $id})
REMOVE p.spouse_election

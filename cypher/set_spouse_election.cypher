// Record a person's spouse election, an edit a client offers once the record states it: the
// surviving widow took dower or a child's part at that person's death. It sets the election only
// where none is recorded and returns what was there before, so the engine refuses an unknown
// person (no row) or a second election (before is set). The counterpart of
// clear_spouse_election.cypher.
MATCH (p:Person {id: $id})
WITH p, p.spouse_election AS before
SET p.spouse_election = coalesce(before, $election)
RETURN p.name AS name, before

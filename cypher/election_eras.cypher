// The rule eras whose spouse share waits on a widow's election, oldest first, with their dates
// as text. end is null for an era still in force.
MATCH (r:Rule {requires_election: true})
RETURN toString(r.start) AS start, toString(r.end_before) AS end
ORDER BY r.start

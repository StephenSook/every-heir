// Each given person's recorded death range and alive_on date, read before a simultaneous death
// is recorded.
MATCH (p:Person) WHERE p.id IN $ids
RETURN p.id AS id, p.died_from AS died_from, p.died_to AS died_to, p.alive_on AS alive_on

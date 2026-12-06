// The tracts a committed family store holds, by id: the order `everyheir holdings` checks
// them in for a death whose date range holds the date (holdings_unclear.cypher).
MATCH (t:Tract)
RETURN t.id AS id
ORDER BY id

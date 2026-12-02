// How many of the given ids name a person already entered.
MATCH (p:Person) WHERE p.id IN $ids
RETURN count(p) AS n

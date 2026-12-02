// Every recorded death in the store, in date order, and whether it is settled. An edit replays
// the deaths that were settled before it, in this order.
MATCH (p:Person) WHERE p.died_from IS NOT NULL
RETURN p.id AS id, p.name AS name,
       EXISTS { MATCH (p)-[:SETTLED_UNDER]->() } AS settled
ORDER BY p.died_from, p.died_to, p.id

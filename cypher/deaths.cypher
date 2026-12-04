// Every recorded death in the store, in date order, and whether it is settled. An edit replays
// the deaths that were settled before it, in this order, and an entered family settles its
// deaths in it. Deaths with the same date range come by name and then id, so a family entered
// from one file settles the same way on every client, whatever ids the client gives its people.
// Two people with the same name and the same death range still fall back to their ids.
MATCH (p:Person) WHERE p.died_from IS NOT NULL
RETURN p.id AS id, p.name AS name,
       EXISTS { MATCH (p)-[:SETTLED_UNDER]->() } AS settled
ORDER BY p.died_from, p.died_to, p.name, p.id

// Every relationship a store holds: its type, the ids at each end and its properties. Read
// with store_nodes.cypher to compare a store with a rebuild by content.
MATCH (a)-[r]->(b)
RETURN type(r) AS type, a.id AS start, b.id AS end, properties(r) AS props

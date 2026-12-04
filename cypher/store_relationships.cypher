// Every relationship a store holds: its type, the ids at each end and its properties. Read
// with store_nodes.cypher to compare a store with a rebuild by content (scripts/build_store.py),
// and by the page for each death's recorded shares, an own family's state and Under the hood's
// relationship count, and by the Android app for its path lines. The page reads path steps from
// owner_path_steps.cypher and path_citations.cypher instead.
MATCH (a)-[r]->(b)
RETURN type(r) AS type, a.id AS start, b.id AS end, properties(r) AS props

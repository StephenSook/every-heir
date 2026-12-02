// Load an export's store relationships after its nodes (load_store_nodes.cypher). Each row
// names its type, the ids it runs between, properties, and dates as {key, value} pairs.
UNWIND $relationships AS row
MATCH (a {id: row.start}), (b {id: row.end})
CREATE (a)-[r:$(row.type)]->(b)
SET r = row.properties
FOREACH (part IN row.dates | SET r[part.key] = date(part.value))

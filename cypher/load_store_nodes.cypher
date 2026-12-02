// Load an export's store nodes into an empty store whose ontology is already applied, the way
// the page and the phones open their own copy of the rules. Each row carries labels,
// properties, and dates as {key, value} pairs that are written back as dates.
UNWIND $nodes AS row
CREATE (n:$(row.labels))
SET n = row.properties
FOREACH (part IN row.dates | SET n[part.key] = date(part.value))

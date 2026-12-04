// Every full-text index a store holds, with its analyzer. scripts/build_store.py compares these
// rows for a committed store and a fresh rebuild. The lookup indexes Relate makes on its own
// carry generated names, so they're left out.
SHOW FULLTEXT INDEXES YIELD name, entityType, labelsOrTypes, properties, options
RETURN name, entityType, labelsOrTypes, properties, options
ORDER BY name

// Every constraint a store holds, name and definition. scripts/build_store.py compares these
// rows for the committed store and a fresh rebuild, so a store built under an older ontology
// is found stale even when its nodes and relationships match.
SHOW CONSTRAINTS

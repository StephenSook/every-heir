// Every node a store holds, with its labels and properties. scripts/build_store.py compares
// these rows for the committed store and a fresh rebuild, because two builds of the same
// store hold the same graph in different bytes.
MATCH (n)
RETURN labels(n) AS labels, properties(n) AS props

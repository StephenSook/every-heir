// A full-text index over every quote's text, statute and survivorship alike, so the law can be
// searched by its own words (search_quotes.cypher). Relate's English analyzer stems each word,
// so "widow" also finds "widows". Graph.new creates it after the rules are loaded, so every
// store holds it, and scripts/build_store.py finds a store without it stale.
CREATE FULLTEXT INDEX quote_text IF NOT EXISTS
FOR (q:Quote) ON EACH [q.text]
OPTIONS {indexConfig: {`fulltext.analyzer`: 'english'}}

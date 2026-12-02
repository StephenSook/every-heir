// The quotes the settled shares cite, as the store holds them: one row per era and quote id.
UNWIND $cited AS c
MATCH (:Rule {id: c.era})-[l:QUOTES {id: c.quote}]->(q:Quote)
RETURN c.era AS era, l.id AS id, q.cite AS cite, q.text AS text,
       q.reading_text AS reading_text, q.url AS url
ORDER BY era, id

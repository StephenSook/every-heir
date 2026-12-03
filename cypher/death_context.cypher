// The decedent, whether they were settled already, and every rule era their death range touches,
// with every era field the settle reads and the era's quotes, so a client that reads only the
// store sees the same era the engine settles under. Eras come in start order and each era's
// quotes in id order, so every client gets the same list.
MATCH (x:Person {id: $x})
OPTIONAL MATCH (r:Rule)
  WHERE x.died_from IS NOT NULL AND r.start <= x.died_to
    AND (r.end_before IS NULL OR x.died_from < r.end_before)
WITH x, r ORDER BY r.start
WITH x, collect(r {.id, .title, .start, .end_before, .verified, .problems, .person_checked,
                   .person_problems, .gap_code, .gap_reason, .spouse_mode, .floor_num,
                   .floor_den, .requires_election, .applies_to, .unsettled_line_counts,
                   .descendants,
                   quotes: COLLECT { MATCH (r)-[l:QUOTES]->(q:Quote)
                                     RETURN {id: l.id, text: q.text, url: q.url,
                                             sha256: q.sha256, file: q.file}
                                     ORDER BY l.id },
                   // The era's quote that names its floor fraction, when the era quotes that
                   // clause apart from its child's-part sentence (engine.py FLOOR_QUOTES).
                   // It compares the fraction's value, as Python does, so 2/10 is one-fifth.
                   floor_quote: head(COLLECT { MATCH (r)-[l:QUOTES]->(:Quote)
                                               WHERE l.id = CASE
                                                              WHEN r.floor_num * 4 = r.floor_den
                                                                THEN 'one-fourth'
                                                              WHEN r.floor_num * 5 = r.floor_den
                                                                THEN 'one-fifth'
                                                            END
                                               RETURN l.id })}) AS eras
RETURN x.id AS id, x.name AS name, x.died_from AS died_from, x.died_to AS died_to,
       x.spouse_election AS election,
       EXISTS { MATCH (x)-[:PASSED_TO]->() } OR EXISTS { MATCH (x)-[:SETTLED_UNDER]->() }
         AS settled,
       eras

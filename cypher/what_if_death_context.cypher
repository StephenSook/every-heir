// death_context.cypher with the era chosen by id instead of by the death's date: the era a
// what-if question names (everyheir what-if --death X --era E). It returns the same fields, so a
// client settles a named-era question with the same code as a real death. An id no era has gives
// an empty eras list, which the engine refuses as no_era. The engine also compares the era's
// quotes with the rule book here, as it does for a real death.
MATCH (x:Person {id: $x})
OPTIONAL MATCH (r:Rule {id: $era})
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

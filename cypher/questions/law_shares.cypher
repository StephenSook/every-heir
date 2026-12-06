// The family half of the page's law search, on the family the page holds: for each statute line
// in $lines ({era, quote}, as the search on the rules store found it, in its order), the shares at
// deaths settled under that era that cite that line, and the owners on $as_of whose land came down
// through one of those shares, with unclear as in law_walk.cypher. The four blocks are
// law_walk.cypher's, text for text (tests/test_law_walk.py pins it). An era this family's graph
// doesn't hold, such as a survivorship rule or an era no death here was settled under, finds no
// share.
UNWIND range(0, size($lines) - 1) AS n
WITH n, $lines[n] AS line
OPTIONAL MATCH (rule:Rule {id: line.era})
WITH n, line, rule, line.quote AS quote_id
WITH n, line, rule, quote_id,
     COLLECT { MATCH (:Tract)<-[:HELD]-(g:Person)
               MATCH (g)-[:PASSED_TO]->{0,30}(o:Person)
               WHERE o.died_from IS NOT NULL AND o.died_from <= date($as_of)
                 AND date($as_of) < o.died_to
               RETURN DISTINCT {id: o.id, name: o.name} AS person
               ORDER BY person.id } AS unclear,
     COLLECT { MATCH (d:Person)-[:SETTLED_UNDER]->(rule)
               MATCH (d)-[e:PASSED_TO]->(:Person)
               WHERE e.rule = rule.id AND e.quote = quote_id AND e.died_to <= date($as_of)
               RETURN e } AS cited
WITH n, line, rule, quote_id, cited, unclear,
     COLLECT { MATCH (d:Person)-[e:PASSED_TO]->(heir:Person)
               WHERE e IN cited
               RETURN {decedent: d.id, decedent_name: d.name, heir: heir.id, heir_name: heir.name,
                       num: toString(e.num), den: toString(e.den)} AS share
               ORDER BY d.id, heir.id } AS shares,
     COLLECT { MATCH (t:Tract)<-[h:HELD]-(g:Person)
               WHERE size(cited) > 0 AND size(unclear) = 0
               MATCH p = (g)-[:PASSED_TO]->{0,30}(o:Person)
               WHERE all(e IN relationships(p) WHERE e.died_to <= date($as_of))
                 AND any(e IN relationships(p) WHERE e IN cited)
                 AND NOT EXISTS { MATCH (o)-[e2:PASSED_TO]->() WHERE e2.died_to <= date($as_of) }
               WITH t, o, reduce(z = [h.num, h.den], e IN relationships(p) |
                      [g1 IN [reduce(w = [z[0], e.den], i IN range(1, 93) |
                                CASE WHEN w[1] = 0 THEN w ELSE [w[1], w[0] % w[1]] END)[0]] |
                        [g2 IN [reduce(w = [e.num, z[1]], i IN range(1, 93) |
                                  CASE WHEN w[1] = 0 THEN w ELSE [w[1], w[0] % w[1]] END)[0]] |
                          [(z[0] / g1) * (e.num / g2), (z[1] / g2) * (e.den / g1)]][0]][0]) AS part
               WITH t, o, collect(part) AS parts
               WITH t, o, reduce(s = [0, 1], f IN parts |
                      [g IN [reduce(z = [s[1], f[1]], i IN range(1, 93) |
                               CASE WHEN z[1] = 0 THEN z ELSE [z[1], z[0] % z[1]] END)[0]] |
                        [n IN [s[0] * (f[1] / g) + f[0] * (s[1] / g)] |
                          [d IN [s[1] / g * f[1]] |
                            [k IN [reduce(z = [abs(n), d], i IN range(1, 93) |
                                     CASE WHEN z[1] = 0 THEN z ELSE [z[1], z[0] % z[1]] END)[0]] |
                              [n / k, d / k]][0]][0]][0]][0]) AS total
               RETURN {tract: t.id, owner: o.id, name: o.name,
                       num: toString(total[0]), den: toString(total[1]),
                       died_unsettled: o.died_to IS NOT NULL AND o.died_to <= date($as_of)} AS owner
               ORDER BY t.id, o.id } AS owners
RETURN line.era AS era, quote_id AS quote, shares, owners, unclear
ORDER BY n

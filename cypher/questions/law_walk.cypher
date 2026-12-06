// Search the law by its own words and walk into the family's shares, on a committed family store
// such as data/every-heir.rl. The full-text index quote_text finds each statute line whose text
// matches $q, one row per rule era that quotes it, in search_quotes.cypher's rows and order. From
// each line: the deaths settled under that rule era (SETTLED_UNDER), the shares at those deaths
// that cite that exact line (PASSED_TO.rule and .quote), and the owners on $as_of whose land
// passed through one of those shares. An owner's num/den is the part of their holding that came
// down a path through such a share, worked out with holdings.cypher's arithmetic, line for line
// (Relate 1.5.0 has no gcd function). A death counts only when it is certainly over by $as_of,
// as in holdings.cypher. unclear lists each person in a tract's chain whose death date range
// contains $as_of, as holdings_unclear.cypher does. It is not known then whether their share had
// passed, so while unclear holds anyone, owners is empty: the date has no answer, as in
// `everyheir holdings`. $q takes the words src/everyheir/search.py's terms() sends. The four
// blocks that read unclear, cited, shares and owners are law_shares.cypher's, text for text: the
// page searches its rules store, then runs that file on the family it holds.
CALL db.index.fulltext.queryNodes('quote_text', $q) YIELD node, score
MATCH (rule)-[l:QUOTES|STATED_BY]->(node)
WITH rule, l.id AS quote_id, node, score
WITH rule, quote_id, node, score,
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
WITH rule, quote_id, node, score, cited, unclear,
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
RETURN quote_id AS quote, rule.id AS era, node.cite AS cite, node.url AS source, shares, owners,
       unclear
ORDER BY score DESC, era, quote

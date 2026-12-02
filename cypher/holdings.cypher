// Who owns what share of a tract on $as_of: follow PASSED_TO from each original holder through
// every death certainly over by $as_of, multiply the fractions along each path, and add up the
// paths that end at the same person. A share passes through at most 30 deaths in a row: settle
// refuses the death that would make it 31 (chain_over_bound.cypher), so no path is cut short. Relate integers are 64-bit, so each step reduces: a
// product cancels across (numerator with the other denominator) before multiplying, and a
// sum adds over the gcd of the denominators and then reduces. Euclid runs as a bounded reduce
// (Relate 1.5.0 has no gcd function), and a one-item list comprehension names each value.
MATCH (t:Tract {id: $tract})<-[h:HELD]-(g:Person)
MATCH p = (g)-[:PASSED_TO]->{0,30}(o:Person)
WHERE all(e IN relationships(p) WHERE e.died_to <= date($as_of))
  AND NOT EXISTS { MATCH (o)-[e2:PASSED_TO]->() WHERE e2.died_to <= date($as_of) }
WITH o, reduce(z = [h.num, h.den], e IN relationships(p) |
       [g1 IN [reduce(w = [z[0], e.den], i IN range(1, 93) |
                 CASE WHEN w[1] = 0 THEN w ELSE [w[1], w[0] % w[1]] END)[0]] |
         [g2 IN [reduce(w = [e.num, z[1]], i IN range(1, 93) |
                   CASE WHEN w[1] = 0 THEN w ELSE [w[1], w[0] % w[1]] END)[0]] |
           [(z[0] / g1) * (e.num / g2), (z[1] / g2) * (e.den / g1)]][0]][0]) AS part
WITH o, collect(part) AS parts
WITH o, size(parts) AS paths, reduce(s = [0, 1], f IN parts |
       [g IN [reduce(z = [s[1], f[1]], i IN range(1, 93) |
                CASE WHEN z[1] = 0 THEN z ELSE [z[1], z[0] % z[1]] END)[0]] |
         [n IN [s[0] * (f[1] / g) + f[0] * (s[1] / g)] |
           [d IN [s[1] / g * f[1]] |
             [k IN [reduce(z = [abs(n), d], i IN range(1, 93) |
                      CASE WHEN z[1] = 0 THEN z ELSE [z[1], z[0] % z[1]] END)[0]] |
               [n / k, d / k]][0]][0]][0]][0]) AS total
RETURN o.id AS owner, o.name AS name, toString(total[0]) AS num, toString(total[1]) AS den,
       paths,
       o.died_to IS NOT NULL AND o.died_to <= date($as_of) AS died_unsettled
ORDER BY owner

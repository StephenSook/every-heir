// Who owns what share of a tract on $as_of: follow PASSED_TO from each original holder through
// every death certainly over by $as_of, multiply the fractions along each path, and add up the
// paths that end at the same person.
MATCH (t:Tract {id: $tract})<-[h:HELD]-(g:Person)
MATCH p = (g)-[:PASSED_TO]->{0,}(o:Person)
WHERE all(e IN relationships(p) WHERE e.died_to <= $as_of)
  AND NOT EXISTS { MATCH (o)-[e2:PASSED_TO]->() WHERE e2.died_to <= $as_of }
WITH o, h.num * reduce(a = 1, e IN relationships(p) | a * e.num) AS n,
     h.den * reduce(a = 1, e IN relationships(p) | a * e.den) AS d
WITH o, collect([n, d]) AS parts
WITH o, size(parts) AS paths,
     reduce(s = [0, 1], f IN parts | [s[0] * f[1] + f[0] * s[1], s[1] * f[1]]) AS raw
WITH o, paths, raw, reduce(z = [raw[0], raw[1]], i IN range(1, 93) |
       CASE WHEN z[1] = 0 THEN z ELSE [z[1], z[0] % z[1]] END)[0] AS g
RETURN o.id AS owner, o.name AS name, raw[0] / g AS num, raw[1] / g AS den, paths,
       o.died_to IS NOT NULL AND o.died_to <= $as_of AS died_unsettled
ORDER BY owner

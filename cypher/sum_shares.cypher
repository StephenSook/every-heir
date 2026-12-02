// The exact sum of one decedent's outgoing shares, reduced. A settled death must give [1, 1].
// Relate 1.5.0 has no gcd function, so Euclid runs as a bounded reduce.
MATCH (:Person {id: $x})-[e:PASSED_TO]->()
WITH collect([e.num, e.den]) AS parts
WITH reduce(s = [0, 1], f IN parts | [s[0] * f[1] + f[0] * s[1], s[1] * f[1]]) AS raw
WITH raw, reduce(z = [raw[0], raw[1]], i IN range(1, 93) |
       CASE WHEN z[1] = 0 THEN z ELSE [z[1], z[0] % z[1]] END)[0] AS g
RETURN raw[0] / g AS num, raw[1] / g AS den

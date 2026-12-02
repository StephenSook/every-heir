// The exact sum of one decedent's outgoing shares, reduced. A settled death must give [1, 1].
// Relate integers are 64-bit, so the sum is reduced after every addition: over the gcd g of
// the two denominators, then over the gcd of the result. Relate 1.5.0 has no gcd function, so
// Euclid runs as a bounded reduce (93 steps covers any pair of 64-bit integers), and a
// one-item list comprehension names each intermediate value.
MATCH (:Person {id: $x})-[e:PASSED_TO]->()
WITH collect([e.num, e.den]) AS parts
WITH reduce(s = [0, 1], f IN parts |
       [g IN [reduce(z = [s[1], f[1]], i IN range(1, 93) |
                CASE WHEN z[1] = 0 THEN z ELSE [z[1], z[0] % z[1]] END)[0]] |
         [n IN [s[0] * (f[1] / g) + f[0] * (s[1] / g)] |
           [d IN [s[1] / g * f[1]] |
             [h IN [reduce(z = [abs(n), d], i IN range(1, 93) |
                      CASE WHEN z[1] = 0 THEN z ELSE [z[1], z[0] % z[1]] END)[0]] |
               [n / h, d / h]][0]][0]][0]][0]) AS total
RETURN toString(total[0]) AS num, toString(total[1]) AS den

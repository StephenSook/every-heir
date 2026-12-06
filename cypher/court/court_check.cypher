// The court check, read-only, on data/court-families.rl: each figure an opinion states beside the
// engine's share for the same owners on the same date. It only reads the stored figures and the
// shares the engine settled. Nothing here is written back or read by the engine.
// One row per figure, by opinion and figure. As check-opinions (court_check._share_on) does, a
// figure is refused when, on its date, the record can't place the owners' shares, for the first
// of three reasons that holds: a death the family's replay took and didn't settle
// (Opinion.refused_deaths) has begun by then (death_refused); a death in the figure's tract has a
// date range that holds the date (as_of_unclear, unclear); or an owner of that tract on that date
// died with nothing settling the estate (owner_estate_unsettled, unsettled_owners). Otherwise the
// owners' shares are added up, an owner the engine gives nothing counts as 0, and the figure
// matches when the two fractions, each reduced, are equal. Each path's share is holdings.cypher's
// product, line for line, then reduced, since a holder's share may be stored as written. The sum
// cancels the common factor before it multiplies (Knuth's form: for a/b + c/d with
// g = gcd(b, d), n = a(d/g) + c(b/g), then n/g2 over (b/g)(d/g2) with g2 = gcd(n, g)), and the
// total is reduced once more at the end. Relate's integers are 64-bit, and check-opinions adds the
// owners' shares in Python: where a step of the sum passes 2^63, this read stops or, adding in
// another order, still answers, while check-opinions may refuse (share_arithmetic_out_of_range) or
// answer. No figure here comes near that. Each figure's words and the file it came from stay on
// the FOUND link and the Opinion node.
MATCH (op:Opinion)-[f:FOUND]->(:Person)
WITH DISTINCT op, f.figure AS figure, f.tract AS tract, f.num AS num, f.den AS den,
     f.as_of AS as_of, f.figure_kind AS kind, f.quote AS quote, f.owners AS owners
WITH op, figure, tract, num, den, as_of, kind, quote, owners,
     COLLECT { MATCH (d:Person)
               WHERE d.id IN op.refused_deaths AND d.died_from IS NOT NULL
                 AND d.died_from <= as_of
               RETURN d.id AS id ORDER BY id } AS refused_deaths,
     COLLECT { MATCH (:Tract {id: tract})<-[:HELD]-(:Person)-[:PASSED_TO]->{0,30}(u:Person)
               WHERE u.died_from IS NOT NULL AND u.died_from <= as_of AND as_of < u.died_to
               RETURN DISTINCT u.id AS id ORDER BY id } AS unclear,
     COLLECT { MATCH (:Tract {id: tract})<-[:HELD]-(:Person)-[:PASSED_TO]->{0,30}(u:Person)
               WHERE u.died_to IS NOT NULL AND u.died_to <= as_of
                 AND NOT EXISTS { MATCH (u)-[e3:PASSED_TO]->() WHERE e3.died_to <= as_of }
               RETURN DISTINCT u.id AS id ORDER BY id } AS unsettled_owners,
     COLLECT { MATCH (:Tract {id: tract})<-[h:HELD]-(g:Person)
               MATCH p = (g)-[:PASSED_TO]->{0,30}(o:Person)
               WHERE o.id IN owners AND all(e IN relationships(p) WHERE e.died_to <= as_of)
                 AND NOT EXISTS { MATCH (o)-[e2:PASSED_TO]->() WHERE e2.died_to <= as_of }
               RETURN [q IN [reduce(z = [h.num, h.den], e IN relationships(p) |
                 [g1 IN [reduce(w = [z[0], e.den], i IN range(1, 93) |
                           CASE WHEN w[1] = 0 THEN w ELSE [w[1], w[0] % w[1]] END)[0]] |
                   [g2 IN [reduce(w = [e.num, z[1]], i IN range(1, 93) |
                             CASE WHEN w[1] = 0 THEN w ELSE [w[1], w[0] % w[1]] END)[0]] |
                     [(z[0] / g1) * (e.num / g2), (z[1] / g2) * (e.den / g1)]][0]][0])] |
                 [k IN [reduce(w = [q[0], q[1]], i IN range(1, 93) |
                          CASE WHEN w[1] = 0 THEN w ELSE [w[1], w[0] % w[1]] END)[0]] |
                   [q[0] / k, q[1] / k]][0]][0] AS part
             } AS parts
WITH op, figure, tract, num, den, as_of, kind, quote, owners, refused_deaths, unclear,
     unsettled_owners, reduce(s = [0, 1], f IN parts |
       [g IN [reduce(z = [s[1], f[1]], i IN range(1, 93) |
                CASE WHEN z[1] = 0 THEN z ELSE [z[1], z[0] % z[1]] END)[0]] |
         [n IN [s[0] * (f[1] / g) + f[0] * (s[1] / g)] |
           [g2 IN [reduce(z = [abs(n), g], i IN range(1, 93) |
                     CASE WHEN z[1] = 0 THEN z ELSE [z[1], z[0] % z[1]] END)[0]] |
             [n / g2, (s[1] / g) * (f[1] / g2)]][0]][0]][0]) AS total
WITH op, figure, tract, num, den, as_of, kind, quote, owners, refused_deaths, unclear,
     unsettled_owners,
     [k IN [reduce(z = [abs(total[0]), total[1]], i IN range(1, 93) |
              CASE WHEN z[1] = 0 THEN z ELSE [z[1], z[0] % z[1]] END)[0]] |
       [total[0] / k, total[1] / k]][0] AS total,
     reduce(w = [num, den], i IN range(1, 93) |
       CASE WHEN w[1] = 0 THEN w ELSE [w[1], w[0] % w[1]] END)[0] AS g,
     CASE WHEN size(refused_deaths) > 0 THEN 'death_refused'
          WHEN size(unclear) > 0 THEN 'as_of_unclear'
          WHEN size(unsettled_owners) > 0 THEN 'owner_estate_unsettled' END AS reason
RETURN op.id AS opinion, figure, kind AS figure_kind,
       kind IN ['court', 'claim_upheld'] AS decided, tract, toString(as_of) AS as_of, owners,
       toString(num) + '/' + toString(den) AS court,
       CASE WHEN reason IS NULL THEN toString(total[0]) + '/' + toString(total[1]) END AS engine,
       CASE WHEN reason IS NOT NULL THEN 'refused'
            WHEN total[0] = num / g AND total[1] = den / g THEN 'matched'
            ELSE 'mismatched' END AS verdict,
       reason, refused_deaths, unclear, unsettled_owners
ORDER BY opinion, figure

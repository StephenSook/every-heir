// The court check, read-only, on data/court-families.rl: each figure an opinion states beside the
// engine's share for the same owners on the same date. It only reads the stored figures and the
// shares the engine settled. Nothing here is written back or read by the engine.
// One row per figure, by opinion and figure. As check-opinions (src/everyheir/court_check.py)
// does, a figure is refused when, on its date, the record can't place the owners' shares: a
// death in the opinion's family that the engine didn't settle has begun by then (unsettled), or
// a death in the figure's tract has a date range that holds the date (unclear). Otherwise the
// owners' shares are added up with holdings.cypher's arithmetic, line for line, an owner the
// engine gives nothing counts as 0, and the figure matches when the fractions are equal. Each
// figure's words and the file it came from stay on the FOUND link and the Opinion node.
MATCH (op:Opinion)-[f:FOUND]->(:Person)
WITH DISTINCT op, f.figure AS figure, f.tract AS tract, f.num AS num, f.den AS den,
     f.as_of AS as_of, f.figure_kind AS kind, f.quote AS quote, f.owners AS owners
WITH op, figure, tract, num, den, as_of, kind, quote, owners,
     COLLECT { MATCH (op)-[:CONCERNS]->(:Tract)<-[:HELD]-(:Person)-[:PASSED_TO]->{0,30}(u:Person)
               WHERE u.died_from IS NOT NULL AND u.died_from <= as_of
                 AND NOT EXISTS { MATCH (u)-[:SETTLED_UNDER]->() }
               RETURN DISTINCT u.id AS id ORDER BY id } AS unsettled,
     COLLECT { MATCH (:Tract {id: tract})<-[:HELD]-(:Person)-[:PASSED_TO]->{0,30}(u:Person)
               WHERE u.died_from IS NOT NULL AND u.died_from <= as_of AND as_of < u.died_to
               RETURN DISTINCT u.id AS id ORDER BY id } AS unclear,
     COLLECT { MATCH (:Tract {id: tract})<-[h:HELD]-(g:Person)
               MATCH p = (g)-[:PASSED_TO]->{0,30}(o:Person)
               WHERE o.id IN owners AND all(e IN relationships(p) WHERE e.died_to <= as_of)
                 AND NOT EXISTS { MATCH (o)-[e2:PASSED_TO]->() WHERE e2.died_to <= as_of }
               RETURN reduce(z = [h.num, h.den], e IN relationships(p) |
                 [g1 IN [reduce(w = [z[0], e.den], i IN range(1, 93) |
                           CASE WHEN w[1] = 0 THEN w ELSE [w[1], w[0] % w[1]] END)[0]] |
                   [g2 IN [reduce(w = [e.num, z[1]], i IN range(1, 93) |
                             CASE WHEN w[1] = 0 THEN w ELSE [w[1], w[0] % w[1]] END)[0]] |
                     [(z[0] / g1) * (e.num / g2), (z[1] / g2) * (e.den / g1)]][0]][0]) AS part
             } AS parts
WITH op, figure, tract, num, den, as_of, kind, quote, owners, unsettled, unclear,
     reduce(s = [0, 1], f IN parts |
       [g IN [reduce(z = [s[1], f[1]], i IN range(1, 93) |
                CASE WHEN z[1] = 0 THEN z ELSE [z[1], z[0] % z[1]] END)[0]] |
         [n IN [s[0] * (f[1] / g) + f[0] * (s[1] / g)] |
           [d IN [s[1] / g * f[1]] |
             [k IN [reduce(z = [abs(n), d], i IN range(1, 93) |
                      CASE WHEN z[1] = 0 THEN z ELSE [z[1], z[0] % z[1]] END)[0]] |
               [n / k, d / k]][0]][0]][0]][0]) AS total
WITH op, figure, tract, num, den, as_of, kind, quote, owners, unsettled, unclear, total,
     CASE WHEN size(unsettled) > 0 THEN 'death_unsettled'
          WHEN size(unclear) > 0 THEN 'as_of_unclear' END AS reason
RETURN op.id AS opinion, figure, kind AS figure_kind,
       kind IN ['court', 'claim_upheld'] AS decided, tract, toString(as_of) AS as_of, owners,
       toString(num) + '/' + toString(den) AS court,
       CASE WHEN reason IS NULL THEN toString(total[0]) + '/' + toString(total[1]) END AS engine,
       CASE WHEN reason IS NOT NULL THEN 'refused'
            WHEN total[0] * den = num * total[1] THEN 'matched'
            ELSE 'mismatched' END AS verdict,
       reason, unsettled, unclear
ORDER BY opinion, figure

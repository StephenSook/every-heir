// Write one death's shares. Runs inside the transaction for that death.
MATCH (x:Person {id: $x}), (r:Rule {id: $rule})
CREATE (x)-[:SETTLED_UNDER]->(r)
WITH x, r
UNWIND $shares AS s
MATCH (h:Person {id: s.heir})
CREATE (x)-[:PASSED_TO {num: s.num, den: s.den, rule: r.id, quote: s.quote,
                        died_from: x.died_from, died_to: x.died_to}]->(h)

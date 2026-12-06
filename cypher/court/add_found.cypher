// One FOUND link for each owner a figure names. Its share num/den is the figure's, for all the
// figure's owners together (owners), on as_of, as the opinion or the held-out answers state it.
UNWIND $opinions AS op
UNWIND op.figures AS f
UNWIND f.owners AS owner
MATCH (o:Opinion {id: op.id}), (p:Person {id: owner})
CREATE (o)-[:FOUND {figure: f.figure, tract: f.tract, num: f.num, den: f.den,
                    as_of: date(f.as_of), figure_kind: f.figure_kind, quote: f.quote,
                    owners: f.owners}]->(p)

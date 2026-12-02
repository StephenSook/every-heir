// Graph type first, then the uniqueness constraints. Setting the graph type again after a
// constraint drops that constraint in Relate 1.5.0, so this order matters.
ALTER CURRENT GRAPH TYPE SET {
  (:Person => {id :: STRING NOT NULL, name :: STRING NOT NULL}),
  (:Tract => {id :: STRING NOT NULL, name :: STRING NOT NULL}),
  (:Rule => {id :: STRING NOT NULL, title :: STRING NOT NULL, start :: DATE NOT NULL,
             verified :: BOOLEAN NOT NULL}),
  (:Quote => {id :: STRING NOT NULL, text :: STRING NOT NULL, url :: STRING NOT NULL,
              sha256 :: STRING NOT NULL}),
  (:SurvivorshipRule => {id :: STRING NOT NULL, title :: STRING NOT NULL,
                         start :: DATE NOT NULL, rule :: STRING NOT NULL,
                         verified :: BOOLEAN NOT NULL}),
  (:Person)-[:CHILD_OF =>]->(:Person),
  (:Person)-[:MARRIED =>]->(:Person),
  (:Person)-[:HELD => {num :: INTEGER NOT NULL, den :: INTEGER NOT NULL}]->(:Tract),
  (:Person)-[:PASSED_TO => {num :: INTEGER NOT NULL, den :: INTEGER NOT NULL,
                            rule :: STRING NOT NULL, quote :: STRING NOT NULL,
                            died_from :: DATE NOT NULL, died_to :: DATE NOT NULL}]->(:Person),
  (:Person)-[:SETTLED_UNDER =>]->(:Rule),
  (:Rule)-[:QUOTES => {id :: STRING NOT NULL}]->(:Quote),
  (:SurvivorshipRule)-[:STATED_BY => {id :: STRING NOT NULL}]->(:Quote)
};
CREATE CONSTRAINT person_id FOR (p:Person) REQUIRE p.id IS UNIQUE;
CREATE CONSTRAINT tract_id FOR (t:Tract) REQUIRE t.id IS UNIQUE;
CREATE CONSTRAINT rule_id FOR (r:Rule) REQUIRE r.id IS UNIQUE;
CREATE CONSTRAINT quote_id FOR (q:Quote) REQUIRE q.id IS UNIQUE;
CREATE CONSTRAINT survivorship_rule_id FOR (s:SurvivorshipRule) REQUIRE s.id IS UNIQUE

// Checks before (a)-[:MARRIED]->(b) is written. A marriage inside one line, a person and their
// own ancestor or descendant within 30 generations (the bound every descent read follows),
// would let one person inherit twice from one death: as the spouse and in the line. Cousins
// are not in one line, so a cousin marriage passes.
MATCH (a:Person {id: $a}), (b:Person {id: $b})
RETURN
  EXISTS { MATCH ANY SHORTEST (a)-[:CHILD_OF]->{1,30}(b) }
    OR EXISTS { MATCH ANY SHORTEST (b)-[:CHILD_OF]->{1,30}(a) } AS married_in_line

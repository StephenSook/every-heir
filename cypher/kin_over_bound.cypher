// Does anyone sit past the relative reads (remote_kin.cypher), which follow 30 CHILD_OF steps up
// from the decedent and 30 down from each ancestor? An ancestor 31 steps up, or a descendant 31
// steps below an ancestor. Settle asks this before the nearest-degree rule and refuses the death
// if so, so no relative is cut off.
MATCH (x:Person {id: $x})
RETURN EXISTS { MATCH (x)-[:CHILD_OF]->{31}(:Person) }
    OR EXISTS { MATCH (x)-[:CHILD_OF]->{1,30}(:Person)<-[:CHILD_OF]-{31}(:Person) } AS over

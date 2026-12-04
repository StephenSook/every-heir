// Does anyone sit past the relative reads (remote_kin.cypher), which follow 30 CHILD_OF steps up
// from the decedent and 30 down from each ancestor? An ancestor 31 steps up by any route, or a
// descendant 31 steps below an ancestor by any route. Any route counts, not only the shortest:
// a share can pass down a long line of people who died first to someone a short route through
// a living relative also reaches. Settle asks this before the nearest-degree rule and refuses
// the death if so, so no relative or line is cut off.
MATCH (x:Person {id: $x})
RETURN EXISTS { MATCH (x)-[:CHILD_OF]->{31}(:Person) }
    OR EXISTS { MATCH (x)-[:CHILD_OF]->{1,30}(:Person)<-[:CHILD_OF]-{31}(:Person) } AS over

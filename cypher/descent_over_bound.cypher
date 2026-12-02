// Does anyone sit 31 CHILD_OF steps below the decedent, one more than the descendant reads
// follow? Settle asks this first and refuses the death if so, so no descendant is cut off.
MATCH (x:Person {id: $x})
RETURN EXISTS { MATCH (x)<-[:CHILD_OF]-{31}(:Person) } AS over

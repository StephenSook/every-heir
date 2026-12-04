// Does anyone sit past the relative reads (remote_kin.cypher), which follow 30 CHILD_OF steps up
// from the decedent and 30 down from each ancestor? It asks by the shortest route: an ancestor
// whose shortest route up is 31 steps, or a descendant 31 steps below an ancestor in reach by
// its shortest route down. A person 32 or more steps away has someone 31 steps away on that
// route, so 31 is enough to ask about. Settle asks this before the nearest-degree rule and
// refuses the death if so, so no relative is cut off, while a long route to someone a short one
// reaches doesn't count. Shortest routes keep it fast on a family with many routes to one person.
MATCH (x:Person {id: $x})
RETURN EXISTS {
         MATCH up = ANY SHORTEST (x)-[:CHILD_OF]->{1,31}(:Person)
         WITH up WHERE length(up) = 31
         RETURN up
       }
    OR EXISTS {
         MATCH ANY SHORTEST (x)-[:CHILD_OF]->{1,30}(a:Person)
         MATCH down = ANY SHORTEST (a)<-[:CHILD_OF]-{1,31}(:Person)
         WITH down WHERE length(down) = 31
         RETURN down
       } AS over

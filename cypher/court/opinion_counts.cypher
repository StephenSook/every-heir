// How many opinions, opinion-to-land links and FOUND links the store holds, so a build can
// refuse one that dropped a figure whose owner or tract it doesn't hold.
RETURN COUNT { MATCH (:Opinion) } AS opinions,
       COUNT { MATCH (:Opinion)-[:CONCERNS]->(:Tract) } AS concerns,
       COUNT { MATCH (:Opinion)-[:FOUND]->(:Person) } AS found

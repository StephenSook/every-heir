// How many opinions, opinion-to-land links and FOUND links the store holds, and how many of those
// FOUND links name a tract the opinion is about, so a build can refuse one that dropped a figure
// whose owner it doesn't hold, or kept one on land the opinion isn't about.
RETURN COUNT { MATCH (:Opinion) } AS opinions,
       COUNT { MATCH (:Opinion)-[:CONCERNS]->(:Tract) } AS concerns,
       COUNT { MATCH (:Opinion)-[:FOUND]->(:Person) } AS found,
       COUNT { MATCH (o:Opinion)-[f:FOUND]->(:Person)
               WHERE EXISTS { MATCH (o)-[:CONCERNS]->(:Tract {id: f.tract}) } } AS found_on_land

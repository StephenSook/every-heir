// The court families' store only: one Opinion node for each family's court opinion, entered
// after every death is settled (src/everyheir/court_store.py), so nothing the engine settles
// reads it. $opinions is court_store.opinions().
UNWIND $opinions AS op
CREATE (:Opinion {id: op.id, cite: op.cite, source: op.source, figures_from: op.figures_from,
                 refused_deaths: op.refused_deaths})

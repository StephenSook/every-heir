// Does a holder of any tract now reach someone through 31 PASSED_TO steps, one more than the
// holdings reads follow? Settle asks this after writing a death's shares, inside the same
// transaction, and refuses the death if so, so every holdings path stays within 30 steps.
RETURN EXISTS { MATCH (:Tract)<-[:HELD]-(g:Person)-[:PASSED_TO]->{31}(:Person) } AS over

// Read the named rule's checks and its quotes without changing the date of death. The quotes let
// the engine refuse a store whose era quotes other text than the rule book (engine.py
// _checked_era), as it does for the era a death falls in (death_context.cypher).
MATCH (r:Rule {id: $id})
RETURN r.id AS id, r.verified AS verified, r.person_checked AS person_checked,
       COLLECT { MATCH (r)-[l:QUOTES]->(q:Quote)
                 RETURN {id: l.id, sha256: q.sha256, text: q.text} ORDER BY l.id } AS quotes

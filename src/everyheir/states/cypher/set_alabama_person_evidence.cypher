MATCH (p:Person {id: $person})
SET p.alabama_parents_complete = $parents_complete,
    p.alabama_survival_confirmed = $survival_confirmed

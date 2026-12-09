MATCH (p:Person {id: $person})
RETURN p.alabama_parents_complete AS alabama_parents_complete,
       p.alabama_survival_confirmed AS alabama_survival_confirmed

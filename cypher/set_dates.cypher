// Replace one person's dates. A null date removes it. The engine runs guard_dates first.
MATCH (p:Person {id: $id})
SET p.born_from = date($born_from), p.born_to = date($born_to),
    p.died_from = date($died_from), p.died_to = date($died_to),
    p.alive_on = date($alive_on)

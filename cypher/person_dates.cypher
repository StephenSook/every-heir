// One person's name and recorded dates, read before an edit moves any of them.
MATCH (p:Person {id: $id})
RETURN p.name AS name, p.born_from AS born_from, p.born_to AS born_to,
       p.died_from AS died_from, p.died_to AS died_to, p.alive_on AS alive_on

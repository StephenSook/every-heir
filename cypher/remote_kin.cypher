// Every blood relative of the decedent reached through a common ancestor, for the nearest-degree
// rule (O.C.G.A. 53-2-1(c)(2) to (c)(8)). One row per path up from the decedent to an ancestor
// and per path down from that ancestor to the relative (0 steps down when the relative is the
// ancestor). A path down through the decedent is left out. The relative's degree is the fewest
// steps up plus down over its rows. Both walks follow at most 30 generations, as the descent
// walks do. Each status says whether the record shows the relative outlived the decedent.
MATCH (x:Person {id: $x})
MATCH up = (x)-[:CHILD_OF]->{1,30}(a:Person)
MATCH down = (a)<-[:CHILD_OF]-{0,30}(r:Person)
WHERE NOT x IN nodes(down)
RETURN r.id AS id, r.name AS name, a.id AS ancestor, length(up) AS up, length(down) AS down,
  [n IN nodes(up) | n.id] AS up_path, [n IN nodes(down) | n.id] AS down_path,
  CASE
    // A death before the decedent's places a person whatever the birth range says, since a
    // birth comes before its own death. A day seen alive doesn't: it can contradict the family
    // in too many ways to prove the birth came first.
    WHEN r.died_to IS NOT NULL AND r.died_to < x.died_from THEN 'predeceased'
    WHEN r.born_from IS NOT NULL AND r.born_from > x.died_to THEN 'born_after'
    WHEN r.born_to IS NOT NULL AND r.born_to >= x.died_from THEN 'birth_unclear'
    WHEN r.died_from IS NOT NULL AND r.died_from > x.died_to THEN 'survives'
    WHEN r.alive_on IS NOT NULL AND r.alive_on > x.died_to THEN 'survives'
    WHEN EXISTS { (r)-[:DIED_WITH]-(x) } THEN 'simultaneous'
    ELSE 'unclear'
  END AS status,
  r.born_from IS NULL AS birth_unrecorded
// The path lists make the order total: two equally short paths to one relative through one
// ancestor otherwise come back in the order the links were entered, which differs by client.
ORDER BY up, down, id, ancestor, up_path, down_path
